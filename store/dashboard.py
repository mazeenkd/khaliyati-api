"""Read-only presentation data for the merchant dashboard."""
from datetime import timedelta
from django.conf import settings
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from . import models as m
from .services import label_for

NAVIGATION = [
    ('المتجر', [
        ('order', 'الطلبات', 'orders'),
        ('contactmessage', 'رسائل العملاء', 'messages'),
    ]),
    ('الكتالوج', [
        ('product', 'المنتجات', 'box'),
        ('category', 'الفئات', 'grid'),
        ('productvariant', 'المخزون والأسعار', 'layers'),
        ('pack', 'الباقات', 'gift'),
    ]),
    ('الموقع والمحتوى', [
        ('contentsection', 'الصفحات والأقسام', 'layout'),
        ('navigationlink', 'قائمة التنقل', 'menu'),
        ('faq', 'الأسئلة الشائعة', 'help'),
        ('testimonial', 'آراء العملاء', 'star'),
        ('valueitem', 'عناصر الثقة', 'shield'),
    ]),
    ('الإعدادات', [
        ('sitesettings', 'هوية المتجر', 'settings'),
        ('wilaya', 'مناطق التوصيل', 'truck'),
        ('user', 'المستخدمون', 'users'),
        ('group', 'الصلاحيات', 'lock'),
    ]),
]

def branding_context():
    site = m.SiteSettings.objects.only('brand_name', 'logo').first()
    return {
        'merchant_brand': site.brand_name if site else 'خليتي',
        'merchant_logo': site.logo.url if site and site.logo else '',
        'merchant_store_url': settings.FRONTEND_URL,
    }


def navigation_context(request, available_apps):
    models = {model['object_name'].lower(): model for app in available_apps for model in app['models']}
    sections = []
    for label, items in NAVIGATION:
        links = []
        for key, name, icon in items:
            model = models.get(key)
            if not model or not model.get('admin_url'):
                continue
            url = model['admin_url']
            links.append({'label': name, 'url': url, 'icon': icon, 'active': request.path.startswith(url)})
        if links:
            sections.append({'label': label, 'items': links, 'expanded': label != 'الموقع والمحتوى' or any(i['active'] for i in links)})
    return {'merchant_navigation': sections,
        'merchant_home': request.path.rstrip('/') == '/admin',
        'merchant_unread': m.ContactMessage.objects.filter(is_read=False).count() if request.user.has_perm('store.view_contactmessage') else None,
    }

def overview_context(request):
    context = {}
    today = timezone.localdate()
    if request.user.has_perm('store.view_order'):
        orders = m.Order.objects.all()
        totals = dict(orders.values('status').annotate(count=Count('id')).values_list('status', 'count'))
        total = sum(totals.values())
        paid = orders.filter(is_paid=True).exclude(status='cancelled').aggregate(total=Sum('total'))['total'] or 0
        context['merchant_metrics'] = [
            {'label':'إجمالي الطلبات','value':total,'caption':'منذ بداية المتجر','icon':'orders','tone':'green','url':'/admin/store/order/'},
            {'label':'بانتظار التأكيد','value':totals.get('pending',0),'caption':'طلبات تحتاج إلى مراجعتك','icon':'clock','tone':'amber','url':'/admin/store/order/?status__exact=pending'},
            {'label':'المبالغ المحصّلة','value':paid,'caption':'الطلبات المدفوعة غير الملغاة','icon':'wallet','tone':'blue','currency':True,'url':'/admin/store/order/?is_paid__exact=1'},
        ]
        start = today - timedelta(days=6)
        counts = dict(orders.filter(created_at__date__gte=start).annotate(day=TruncDate('created_at')).values('day').annotate(count=Count('id')).values_list('day','count'))
        days = [start + timedelta(days=i) for i in range(7)]
        maximum = max([counts.get(day,0) for day in days] + [1])
        context['merchant_chart'] = [{'day':day,'count':counts.get(day,0),'height':round(counts.get(day,0)/maximum*100),'today':day==today} for day in days]
        context['merchant_period_orders'] = sum(counts.get(day,0) for day in days)
        context['merchant_recent_orders'] = orders.select_related('wilaya')[:6]
        context['merchant_statuses'] = [{'key':key,'label':label,'count':totals.get(key,0),'percent':round(totals.get(key,0)/max(total,1)*100)} for key,label in m.Order.STATUS]
    if request.user.has_perm('store.view_product'):
        context.setdefault('merchant_metrics', []).append({'label':'منتجات منشورة','value':m.Product.objects.filter(is_active=True,category__is_active=True).count(),'caption':'جاهزة للعرض في المتجر','icon':'box','tone':'violet','url':'/admin/store/product/?is_active__exact=1'})
    if request.user.has_perm('store.view_productvariant'):
        low = m.ProductVariant.objects.filter(is_active=True,product__is_active=True,stock_quantity__lte=5).select_related('product').order_by('stock_quantity','id')
        context['merchant_low_stock'] = list(low[:5])
        for variant in context['merchant_low_stock']:
            variant.display_size = label_for(variant)
        context['merchant_low_count'] = low.count()
    return context
