from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin, GroupAdmin
from django.contrib.auth.models import User, Group
from django.core.exceptions import ValidationError
from django.db.models import Count, Sum, F
from django.utils.html import format_html
from . import models as m
from .services import ALLOWED_TRANSITIONS, transition_order

class Dashboard(admin.AdminSite):
    site_header='خليتي | إدارة المتجر'
    site_title='لوحة إدارة خليتي'
    index_title='نظرة عامة'
    index_template='admin/store_index.html'
    def index(self,request,extra_context=None):
        context=extra_context or {}
        if request.user.has_perm('store.view_order'):
            context['metrics']={'orders':m.Order.objects.count(),'pending':m.Order.objects.filter(status='pending').count(),
                'revenue':m.Order.objects.filter(is_paid=True).exclude(status='cancelled').aggregate(total=Sum('total'))['total'] or 0,
                'low_stock':m.ProductVariant.objects.filter(is_active=True,stock_quantity__lte=5).count()}
            context['recent_orders']=m.Order.objects.select_related('wilaya')[:8]
        return super().index(request,extra_context=context)

dashboard=Dashboard(name='admin')
dashboard.register(User,UserAdmin)
dashboard.register(Group,GroupAdmin)

class ThemedAdmin(admin.ModelAdmin):
    class Media: css={'all':('admin/store.css',)}

class CategoryAdmin(ThemedAdmin):
    list_display=['name','slug','is_active','sort_order']
    list_editable=['is_active','sort_order']
    search_fields=['name','slug']
    prepopulated_fields={'slug':('name',)}
    list_filter=['is_active']

class ImageInline(admin.TabularInline):
    model=m.ProductImage
    extra=1
class VariantInline(admin.TabularInline):
    model=m.ProductVariant
    extra=1
class AttributeInline(admin.TabularInline):
    model=m.ProductAttribute
    extra=0
class ProductAdmin(ThemedAdmin):
    list_display=['name','category','type','is_active','is_best_seller','is_featured','sort_order']
    list_editable=['is_active','is_best_seller','is_featured','sort_order']
    list_filter=['category','type','is_active','is_best_seller']
    search_fields=['name','slug','variants__sku']
    prepopulated_fields={'slug':('name',)}
    inlines=[VariantInline,ImageInline,AttributeInline]
    save_on_top=True

class VariantAdmin(ThemedAdmin):
    list_display=['sku','product','label','price','stock_quantity','is_active']
    list_editable=['price','stock_quantity','is_active']
    search_fields=['sku','product__name','label']
    list_filter=['is_active','product__category']
    autocomplete_fields=['product']

class PackItemInline(admin.TabularInline):
    model=m.PackItem
    extra=1
class PackAdmin(ThemedAdmin):
    list_display=['name','price','stock_quantity','is_active','sort_order']
    list_editable=['price','stock_quantity','is_active','sort_order']
    search_fields=['name','slug']
    prepopulated_fields={'slug':('name',)}
    inlines=[PackItemInline]

class WilayaAdmin(ThemedAdmin):
    list_display=['code','name','home_delivery_price','office_delivery_price','is_active']
    list_editable=['home_delivery_price','office_delivery_price','is_active']
    search_fields=['name']
    list_filter=['is_active']
    list_per_page=100

class SiteSettingsAdmin(ThemedAdmin):
    fieldsets=[('هوية المتجر',{'fields':['brand_name','tagline','logo','primary_color','accent_color','background_color']}),
        ('التواصل',{'fields':['phone','whatsapp','email','instagram','facebook','working_hours']}),
        ('الواجهة الرئيسية',{'fields':['announcement','hero_eyebrow','hero_title','hero_highlight','hero_description','hero_image','hero_image_url','hero_cta_label','hero_cta_url']}),
        ('التذييل والسياسات',{'fields':['footer_text','terms','shipping_policy']}),
        ('محركات البحث',{'fields':['seo_title','seo_description']})]
    def has_add_permission(self,request): return not m.SiteSettings.objects.exists() and super().has_add_permission(request)
    def has_delete_permission(self,request,obj=None): return False

class ContentAdmin(ThemedAdmin):
    list_display=['key','title','is_active','sort_order']
    list_editable=['is_active','sort_order']
    search_fields=['key','title','body']

class NavigationAdmin(ThemedAdmin):
    list_display=['label','url','is_active','sort_order']
    list_editable=['url','is_active','sort_order']

class ValueAdmin(ThemedAdmin):
    list_display=['title','group','icon','is_active','sort_order']
    list_editable=['is_active','sort_order']
    list_filter=['group']

class FAQAdmin(ThemedAdmin):
    list_display=['question','category','is_active','sort_order']
    list_editable=['is_active','sort_order']
    search_fields=['question','answer']
    list_filter=['category','is_active']

class TestimonialAdmin(ThemedAdmin):
    list_display=['name','city','rating','is_example','is_active']
    list_editable=['is_active']

class MessageAdmin(ThemedAdmin):
    list_display=['name','email','is_read','created_at']
    list_editable=['is_read']
    readonly_fields=['name','email','message','created_at']
    search_fields=['name','email','message']
    list_filter=['is_read','created_at']
    def has_add_permission(self,request): return False

class OrderInline(admin.TabularInline):
    model=m.OrderItem
    fields=['product_name','variant_label','sku','unit_price','quantity','line_total']
    readonly_fields=fields
    extra=0
    can_delete=False
    def has_add_permission(self,request,obj=None): return False

class OrderForm(forms.ModelForm):
    class Meta:
        model=m.Order
        fields='__all__'
    def clean_status(self):
        value=self.cleaned_data['status']
        if self.instance.pk:
            old=m.Order.objects.get(pk=self.instance.pk).status
            if value!=old and value not in ALLOWED_TRANSITIONS[old]:
                raise ValidationError('اتبع مراحل الطلب. لا يمكن إعادة فتح طلب ملغى أو مسلّم.')
        return value

class OrderAdmin(ThemedAdmin):
    form=OrderForm
    list_display=['number','customer','phone','wilaya','total','status','is_paid','created_at']
    list_filter=['status','is_paid','delivery_method','wilaya','created_at']
    search_fields=['number','phone','first_name','last_name']
    readonly_fields=['number','first_name','last_name','phone','wilaya','wilaya_name','commune','address','delivery_method','notes',
        'subtotal','shipping','discount','total','created_at','updated_at']
    exclude=['idempotency_key','request_fingerprint']
    inlines=[OrderInline]
    date_hierarchy='created_at'
    save_on_top=True
    def customer(self,obj): return f'{obj.first_name} {obj.last_name}'
    customer.short_description='العميل'
    def has_add_permission(self,request): return False
    def has_delete_permission(self,request,obj=None): return False
    def save_model(self,request,obj,form,change):
        transition_order(obj.pk,obj.status,notes=obj.admin_notes,is_paid=obj.is_paid)

for model,model_admin in [(m.Category,CategoryAdmin),(m.Product,ProductAdmin),(m.ProductVariant,VariantAdmin),
    (m.Pack,PackAdmin),(m.Wilaya,WilayaAdmin),(m.SiteSettings,SiteSettingsAdmin),(m.NavigationLink,NavigationAdmin),
    (m.ContentSection,ContentAdmin),(m.ValueItem,ValueAdmin),(m.FAQ,FAQAdmin),(m.Testimonial,TestimonialAdmin),
    (m.ContactMessage,MessageAdmin),(m.Order,OrderAdmin)]:
    dashboard.register(model,model_admin)
