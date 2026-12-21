from urllib.parse import urlencode

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin, GroupAdmin
from django.contrib.auth.models import User, Group
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils.html import format_html
from . import models as m
from .services import ALLOWED_TRANSITIONS, label_for, transition_order
from .catalog_forms import (
    CategoryForm, ImageForm, PackForm, ProductForm, VariantForm, VariantInlineFormSet,
)

from .dashboard import branding_context, navigation_context, overview_context

class Dashboard(admin.AdminSite):
    site_header = 'خليتي | إدارة المتجر'
    site_title = 'لوحة إدارة خليتي'
    index_title = 'نظرة عامة'
    index_template = 'admin/store_index.html'
    enable_nav_sidebar = False

    def each_context(self, request):
        context = super().each_context(request)
        context.update(branding_context())
        if self.has_permission(request):
            context.update(navigation_context(request, context['available_apps']))
        return context

    def index(self, request, extra_context=None):
        context = overview_context(request)
        context.update(extra_context or {})
        return super().index(request, extra_context=context)

dashboard=Dashboard(name='admin')
dashboard.register(User,UserAdmin)
dashboard.register(Group,GroupAdmin)

class ThemedAdmin(admin.ModelAdmin):
    class Media: css={'all':('admin/store.css',)}

class CatalogAdmin(ThemedAdmin):
    change_form_template = 'admin/catalog_form.html'
    change_list_template = 'admin/catalog_list.html'
    list_per_page = 25

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in ('category', 'product') and field:
            # Keep quick creation alongside the picker.
            field.widget.can_change_related = False
            field.widget.can_view_related = False
            field.widget.can_delete_related = False
        return field


class CategoryAdmin(CatalogAdmin):
    form = CategoryForm
    fieldsets = [
        ('بيانات الفئة', {'fields': ['name', 'image', 'description', 'is_active']}),
        ('إعدادات إضافية', {'fields': ['image_url', 'sort_order', 'slug'], 'classes': ['collapse']}),
    ]
    list_display = ['name', 'is_active', 'sort_order']
    list_editable = ['is_active', 'sort_order']
    search_fields = ['name', 'slug']
    list_filter = ['is_active']


class ImageInline(admin.StackedInline):
    model = m.ProductImage
    form = ImageForm
    verbose_name = 'صورة'
    verbose_name_plural = 'صور المنتج'
    fieldsets = [
        (None, {'fields': ['image']}),
        ('خيارات الصورة', {'fields': ['image_url', 'alt', ('is_primary', 'is_active'), 'sort_order'],
                          'classes': ['collapse']}),
    ]

    def get_extra(self, request, obj=None, **kwargs):
        return 0 if obj and obj.images.exists() else 1


variant_fields = [
    (None, {'fields': [('price', 'stock_quantity'), ('size_value', 'size_unit')]}),
    ('الخصم وتفاصيل الخيار', {'fields': ['compare_at_price', 'label', 'sku', ('is_active', 'is_default')],
                              'classes': ['collapse']}),
]


class VariantInline(admin.StackedInline):
    model = m.ProductVariant
    form = VariantForm
    formset = VariantInlineFormSet
    verbose_name = 'خيار'
    verbose_name_plural = 'السعر والمخزون'
    fieldsets = variant_fields
    extra = 0

    def get_min_num(self, request, obj=None, **kwargs):
        return 1 if self.has_add_permission(request, obj) else 0

    def get_formset(self, request, obj=None, **kwargs):
        return super().get_formset(request, obj, validate_min=True, **kwargs)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_for_update() if request.method == 'POST' else qs


class AttributeInline(admin.StackedInline):
    model = m.ProductAttribute
    extra = 0
    classes = ['collapse']
    fieldsets = [
        (None, {'fields': ['label', 'value']}),
        ('خيارات العرض', {'fields': ['is_active', 'sort_order'], 'classes': ['collapse']}),
    ]


def product_caption(product, subtitle):
    from django.conf import settings
    images = product.images.all()
    image = next((item for item in images if item.is_primary), None) or next(iter(images), None)
    url = ''
    if image:
        url = image.image.url if image.image else image.image_url
        if not image.image and url.startswith('/'):
            url = settings.FRONTEND_URL + url
    if url:
        thumbnail = format_html('<img src="{}" alt="" loading="lazy">', url)
    else:
        thumbnail = format_html('<span class="table-product-placeholder">{}</span>', '⬡')
    return format_html(
        '<span class="table-product">{}<span><strong>{}</strong><small>{}</small></span></span>',
        thumbnail, product.name, subtitle,
    )


class ProductAdmin(CatalogAdmin):
    form = ProductForm
    fieldsets = [
        ('بيانات المنتج', {'fields': [('name', 'category'), 'is_active']}),
        ('الوصف وكلمات البحث', {'fields': ['short_description', 'description', 'tags'], 'classes': ['collapse']}),
        ('العرض وإعدادات الرابط', {'fields': [('is_best_seller', 'is_featured'), 'sort_order', 'type', 'slug'],
                                    'classes': ['collapse']}),
    ]
    list_display = ['product_title', 'is_active', 'is_best_seller', 'is_featured', 'sort_order']
    list_editable = ['is_active', 'is_best_seller', 'is_featured', 'sort_order']
    list_filter = ['category', 'is_active', 'is_best_seller', 'type']
    search_fields = ['name', 'slug', 'variants__sku']
    inlines = [VariantInline, ImageInline, AttributeInline]

    def get_list_display(self, request):
        if request.user.has_perm('store.view_productvariant') and '_popup' not in request.GET:
            return ['product_title', 'inventory', *self.list_display[1:]]
        return self.list_display

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('category').prefetch_related('images', 'variants')

    @admin.display(description='المنتج', ordering='name')
    def product_title(self, obj):
        return product_caption(obj, obj.category.name)

    @admin.display(description='المخزون')
    def inventory(self, obj):
        total = sum(v.stock_quantity for v in obj.variants.all() if v.is_active)
        query = urlencode({'product__id__exact': obj.pk})
        return format_html('<a class="stock-link" href="{}?{}">{}</a>',
                           reverse('admin:store_productvariant_changelist'), query,
                           f'{total} متوفر' if total else 'غير متوفر')

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        if formset.model not in (m.ProductVariant, m.ProductImage):
            return
        if not (formset.new_objects or formset.changed_objects or formset.deleted_objects):
            return
        flag = 'is_default' if formset.model is m.ProductVariant else 'is_primary'
        options = formset.model.objects.filter(product=form.instance)
        selected = options.filter(is_active=True, **{flag: True}).first()
        if not selected:
            selected = options.filter(is_active=True).first()
            if selected:
                options.filter(**{flag: True}).update(**{flag: False})
                options.filter(pk=selected.pk).update(**{flag: True})


class AvailabilityFilter(admin.SimpleListFilter):
    title = 'المخزون'
    parameter_name = 'stock'
    template = 'admin/stock_filter.html'

    def lookups(self, request, model_admin):
        return [('empty', 'نفد'), ('low', 'من ١ إلى ٥'), ('ready', 'أكثر من ٥')]

    def queryset(self, request, queryset):
        if self.value() == 'empty':
            return queryset.filter(stock_quantity=0)
        if self.value() == 'low':
            return queryset.filter(stock_quantity__range=(1, 5))
        if self.value() == 'ready':
            return queryset.filter(stock_quantity__gt=5)
        return queryset


class StockAdmin(CatalogAdmin):
    # Read editable rows under the same transaction as the bulk save.
    @transaction.atomic
    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        listing = getattr(response, 'context_data', {}).get('cl')
        if listing and listing.formset and listing.formset.is_bound and any(listing.formset.errors):
            # An order may move a row out of the selected stock filter.
            # Keep each submitted form and error beside its own product.
            objects = [form.instance for form in listing.formset.forms]
            if all(obj.pk for obj in objects):
                listing.result_list = objects
                listing.result_count = len(objects)
        return response

    def _get_list_editable_queryset(self, request, prefix):
        return super()._get_list_editable_queryset(request, prefix).select_for_update()

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.method == 'POST' and request.resolver_match.url_name.endswith('_change'):
            return qs.select_for_update()
        return qs

    def get_changelist_form(self, request, **kwargs):
        return super().get_changelist_form(request, form=self.form, **kwargs)


class VariantAdmin(StockAdmin):
    form = VariantForm
    list_display = ['option', 'price', 'stock_quantity', 'is_active']
    list_editable = ['price', 'stock_quantity', 'is_active']
    search_fields = ['sku', 'product__name', 'label']
    list_filter = [AvailabilityFilter, 'is_active', 'product__category']
    autocomplete_fields = ['product']
    ordering = ['product__name', 'id']
    fieldsets = [
        ('المنتج', {'fields': ['product']}),
        ('السعر والمخزون', variant_fields[0][1]),
        variant_fields[1],
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('product').prefetch_related('product__images')

    @admin.display(description='المنتج والحجم', ordering='product__name')
    def option(self, obj):
        return product_caption(obj.product, label_for(obj))

    def save_model(self, request, obj, form, change):
        if not change and obj.is_active and not obj.product.variants.filter(is_default=True).exists():
            obj.is_default = True
        super().save_model(request, obj, form, change)


class PackItemInline(admin.StackedInline):
    model = m.PackItem
    extra = 0
    verbose_name = 'منتج'
    verbose_name_plural = 'محتويات الباقة'
    fieldsets = [
        (None, {'fields': [('name', 'quantity')]}),
        ('خيارات العرض', {'fields': ['is_active', 'sort_order'], 'classes': ['collapse']}),
    ]


class PackAdmin(StockAdmin):
    form = PackForm
    list_display = ['name', 'price', 'stock_quantity', 'is_active', 'sort_order']
    list_editable = ['price', 'stock_quantity', 'is_active', 'sort_order']
    search_fields = ['name', 'slug']
    list_filter = [AvailabilityFilter, 'is_active']
    fieldsets = [
        ('بيانات الباقة', {'fields': ['name', ('price', 'stock_quantity'), 'image', 'description', 'is_active']}),
        ('الخصم وإعدادات العرض', {'fields': ['original_price', 'image_url', 'sort_order', 'slug'],
                                  'classes': ['collapse']}),
    ]
    inlines = [PackItemInline]


class WilayaAdmin(ThemedAdmin):
    list_display=['code','name','home_delivery_price','office_delivery_price','is_active']
    list_editable=['home_delivery_price','office_delivery_price','is_active']
    search_fields=['name']
    list_filter=['is_active']
    list_per_page=100

class SiteSettingsAdmin(ThemedAdmin):
    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        for name in ['primary_color', 'accent_color', 'background_color']:
            if name in form.base_fields:
                form.base_fields[name].widget = forms.TextInput(attrs={'type': 'color'})
        return form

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
    fieldsets = [
        ('متابعة الطلب', {'fields': [('status', 'is_paid'), 'admin_notes']}),
        ('بيانات العميل والتوصيل', {'fields': ['number', ('first_name', 'last_name'), 'phone', ('wilaya', 'wilaya_name'), ('commune', 'delivery_method'), 'address', 'notes']}),
        ('ملخص المبلغ', {'fields': [('subtotal', 'shipping'), ('discount', 'total')]}),
        ('سجل الطلب', {'fields': [('created_at', 'updated_at')], 'classes': ['collapse']}),
    ]

    @admin.display(description='الحالة', ordering='status')
    def status_badge(self, obj):
        return format_html('<span class="m-status status-{}"><i></i>{}</span>', obj.status, obj.get_status_display())

    form=OrderForm
    list_display=['number','customer','phone','wilaya','total','status_badge','is_paid','created_at']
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
