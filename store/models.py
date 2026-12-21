import uuid
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator, FileExtensionValidator
from django.db import models
from django.db.models import Q
from django.utils.text import slugify

MONEY = {'max_digits': 12, 'decimal_places': 2, 'validators': [MinValueValidator(Decimal('0'))]}

def validate_image_size(file):
    if file.size > 8 * 1024 * 1024:
        raise ValidationError('حجم الصورة الأقصى 8 ميغابايت.')

def image_field(folder):
    return models.ImageField(upload_to=folder, blank=True, validators=[validate_image_size,
        FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp', 'gif'])])

class OrderedActive(models.Model):
    sort_order = models.PositiveIntegerField('الترتيب', default=0)
    is_active = models.BooleanField('منشور', default=True)
    class Meta:
        abstract = True
        ordering = ['sort_order', 'id']

class Category(OrderedActive):
    name = models.CharField('الاسم', max_length=160)
    slug = models.SlugField('الرابط المختصر', max_length=180, unique=True, allow_unicode=True)
    description = models.TextField('الوصف', blank=True)
    image = image_field('categories/')
    image_url = models.CharField('رابط صورة بديل', max_length=500, blank=True, help_text='رابط كامل أو مسار داخل الموقع مثل /images/...')
    class Meta(OrderedActive.Meta):
        verbose_name = 'فئة'
        verbose_name_plural = 'الفئات'
    def __str__(self): return self.name

class Product(OrderedActive):
    name = models.CharField('الاسم', max_length=200)
    slug = models.SlugField('الرابط المختصر', max_length=220, unique=True, allow_unicode=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products', verbose_name='الفئة')
    type = models.CharField('نوع المنتج', max_length=80, default='natural', help_text='وسم حر: honey أو natural أو أي نوع جديد.')
    short_description = models.CharField('وصف مختصر', max_length=500)
    description = models.TextField('الوصف الكامل', blank=True)
    is_featured = models.BooleanField('منتج مميز', default=False)
    is_best_seller = models.BooleanField('الأكثر طلباً', default=False)
    tags = models.JSONField('وسوم البحث', default=list, blank=True, help_text='قائمة نصوص مثل ["طبيعي", "سواك"]')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta(OrderedActive.Meta):
        verbose_name = 'منتج'
        verbose_name_plural = 'المنتجات'
    def clean(self):
        if not isinstance(self.tags, list) or any(not isinstance(tag, str) for tag in self.tags):
            raise ValidationError({'tags': 'أدخل قائمة نصوص.'})
    def __str__(self): return self.name

class ProductImage(OrderedActive):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = image_field('products/')
    image_url = models.CharField('رابط صورة بديل', max_length=500, blank=True)
    alt = models.CharField('وصف الصورة', max_length=240, blank=True)
    is_primary = models.BooleanField('الصورة الرئيسية', default=False)
    class Meta(OrderedActive.Meta):
        verbose_name = 'صورة منتج'
        verbose_name_plural = 'صور المنتجات'
    def clean(self):
        if not self.image and not self.image_url:
            raise ValidationError('ارفع صورة أو أدخل رابطها.')

class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    sku = models.CharField('رمز المخزون', max_length=100, unique=True)
    label = models.CharField('اسم الخيار', max_length=100, blank=True, help_text='مثلاً: قطعة واحدة، ناعم، كبير. اتركه فارغاً لاستخدام الحجم.')
    size_value = models.DecimalField('الحجم / العدد', max_digits=9, decimal_places=2, default=1, validators=[MinValueValidator(Decimal('.01'))])
    size_unit = models.CharField('الوحدة', max_length=30, default='piece', help_text='g, kg, ml, l, piece أو وحدة مخصصة')
    price = models.DecimalField('السعر (دج)', **MONEY)
    compare_at_price = models.DecimalField('السعر السابق', null=True, blank=True, **MONEY)
    stock_quantity = models.PositiveIntegerField('المخزون', default=0)
    is_default = models.BooleanField('الخيار الافتراضي', default=False)
    is_active = models.BooleanField('متاح للبيع', default=True)
    class Meta:
        ordering = ['id']
        verbose_name = 'خيار منتج'
        verbose_name_plural = 'خيارات المنتجات'
        constraints = [models.CheckConstraint(condition=Q(price__gte=0), name='variant_nonnegative_price'),
            models.UniqueConstraint(fields=['product'], condition=Q(is_default=True), name='one_default_variant')]
    def clean(self):
        if self.price is not None and self.compare_at_price is not None and self.compare_at_price < self.price:
            raise ValidationError({'compare_at_price': 'السعر السابق يجب ألا يقل عن السعر الحالي.'})
    def __str__(self): return f'{self.product.name} — {self.label or str(self.size_value) + " " + self.size_unit}'

class ProductAttribute(OrderedActive):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='attributes')
    label = models.CharField('العنوان', max_length=100)
    value = models.TextField('القيمة')
    class Meta(OrderedActive.Meta):
        verbose_name = 'خاصية'
        verbose_name_plural = 'خصائص المنتج'

class Pack(OrderedActive):
    name = models.CharField('الاسم', max_length=180)
    slug = models.SlugField('الرابط المختصر', max_length=200, unique=True, allow_unicode=True)
    description = models.TextField('الوصف', blank=True)
    image = image_field('packs/')
    image_url = models.CharField('رابط صورة بديل', max_length=500, blank=True)
    price = models.DecimalField('السعر (دج)', **MONEY)
    original_price = models.DecimalField('السعر قبل الخصم', **MONEY)
    stock_quantity = models.PositiveIntegerField('عدد الباقات المتاحة', default=0, help_text='مخزون الباقة مستقل عن مخزون المنتجات الفردية.')
    class Meta(OrderedActive.Meta):
        verbose_name = 'باقة'
        verbose_name_plural = 'الباقات'
    def clean(self):
        if self.original_price is not None and self.price is not None and self.original_price < self.price:
            raise ValidationError({'original_price': 'يجب ألا يقل عن سعر الباقة.'})
    def __str__(self): return self.name

class PackItem(OrderedActive):
    pack = models.ForeignKey(Pack, on_delete=models.CASCADE, related_name='items')
    name = models.CharField('محتوى الباقة', max_length=200)
    quantity = models.PositiveIntegerField('العدد', default=1, validators=[MinValueValidator(1)])

class Wilaya(models.Model):
    code = models.PositiveSmallIntegerField('الرمز', primary_key=True)
    name = models.CharField('الولاية', max_length=100)
    home_delivery_price = models.DecimalField('توصيل للمنزل (دج)', **MONEY)
    office_delivery_price = models.DecimalField('توصيل للمكتب (دج)', **MONEY)
    is_active = models.BooleanField('التوصيل متاح', default=True)
    class Meta:
        ordering = ['code']
        verbose_name = 'ولاية وتوصيل'
        verbose_name_plural = 'الولايات وأسعار التوصيل'
    def __str__(self): return f'{self.code:02} — {self.name}'

class SiteSettings(models.Model):
    brand_name = models.CharField('اسم المتجر', max_length=120, default='رحيق الخلية')
    tagline = models.CharField('وصف العلامة', max_length=200, default='خيرات طبيعية من قلب الجزائر')
    announcement = models.CharField('شريط الإعلان', max_length=300, blank=True)
    logo = image_field('site/')
    phone = models.CharField('الهاتف', max_length=40, blank=True)
    whatsapp = models.CharField('واتساب (رمز البلد وأرقام فقط)', max_length=30, blank=True)
    email = models.EmailField('البريد الإلكتروني', blank=True)
    instagram = models.URLField('إنستغرام', blank=True)
    facebook = models.URLField('فيسبوك', blank=True)
    working_hours = models.CharField('أوقات العمل', max_length=200, blank=True)
    hero_title = models.CharField('عنوان الواجهة', max_length=200, default='من خيرات الخلية')
    hero_highlight = models.CharField('العنوان الملون', max_length=200, default='إلى بيتك')
    hero_eyebrow = models.CharField('النص الصغير', max_length=160, default='من أرضنا، بكل عناية')
    hero_description = models.TextField('وصف الواجهة', blank=True)
    hero_image = image_field('site/')
    hero_image_url = models.CharField('رابط صورة الواجهة', max_length=500, default='/images/hero/golden-apiary.webp')
    hero_cta_label = models.CharField('زر الواجهة', max_length=80, default='اكتشف منتجاتنا')
    hero_cta_url = models.CharField('رابط الزر', max_length=250, default='/shop')
    primary_color = models.CharField('اللون الرئيسي', max_length=7, default='#163e2d')
    accent_color = models.CharField('لون التمييز', max_length=7, default='#d99423')
    background_color = models.CharField('لون الخلفية', max_length=7, default='#fbf8f1')
    footer_text = models.TextField('نص التذييل', blank=True)
    terms = models.TextField('الشروط والأحكام', blank=True)
    shipping_policy = models.TextField('سياسة التوصيل', blank=True)
    seo_title = models.CharField('عنوان محركات البحث', max_length=200, blank=True)
    seo_description = models.TextField('وصف محركات البحث', blank=True)
    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
    def clean(self):
        import re
        for field in ['primary_color', 'accent_color', 'background_color']:
            if not re.fullmatch(r'#[0-9a-fA-F]{6}', getattr(self, field)):
                raise ValidationError({field: 'أدخل لوناً مثل #163e2d'})
        if self.whatsapp and not re.fullmatch(r'\d{7,20}', self.whatsapp):
            raise ValidationError({'whatsapp': 'أدخل رمز البلد والرقم باستخدام الأرقام فقط.'})
    class Meta:
        verbose_name = 'إعدادات الموقع'
        verbose_name_plural = 'إعدادات الموقع'
    def __str__(self): return self.brand_name

class NavigationLink(OrderedActive):
    label = models.CharField('العنوان', max_length=100)
    url = models.CharField('الرابط', max_length=250)
    class Meta(OrderedActive.Meta):
        verbose_name = 'رابط قائمة'
        verbose_name_plural = 'قائمة التنقل'
    def __str__(self): return self.label

class ContentSection(OrderedActive):
    key = models.SlugField('المعرف', unique=True, max_length=100, help_text='hero, categories, bestsellers, why, blends, story, packs, testimonials, faq, about, contact')
    eyebrow = models.CharField('عنوان صغير', max_length=180, blank=True)
    title = models.CharField('العنوان', max_length=240, blank=True)
    body = models.TextField('النص', blank=True)
    image = image_field('content/')
    image_url = models.CharField('رابط الصورة', max_length=500, blank=True)
    button_label = models.CharField('نص الرابط', max_length=100, blank=True)
    button_url = models.CharField('الرابط', max_length=250, blank=True)
    class Meta(OrderedActive.Meta):
        verbose_name = 'قسم ومحتوى'
        verbose_name_plural = 'محتوى صفحات الموقع'
    def __str__(self): return self.key + ' — ' + self.title

class ValueItem(OrderedActive):
    group = models.CharField('المجموعة', max_length=30, choices=[('trust','عناصر الثقة'),('why','لماذا نحن'),('about','قيمنا')])
    title = models.CharField('العنوان', max_length=160)
    body = models.TextField('النص', blank=True)
    icon = models.CharField('الأيقونة', max_length=30, default='leaf', choices=[('leaf','ورقة'),('wallet','دفع'),('truck','شحن'),('package','تغليف'),('flower','زهرة'),('heart','قلب')])
    class Meta(OrderedActive.Meta):
        verbose_name = 'قيمة وثقة'
        verbose_name_plural = 'عناصر الثقة وقيم المتجر'

class FAQ(OrderedActive):
    category = models.CharField('المجموعة', max_length=100)
    question = models.CharField('السؤال', max_length=300)
    answer = models.TextField('الجواب')
    class Meta(OrderedActive.Meta):
        verbose_name = 'سؤال شائع'
        verbose_name_plural = 'الأسئلة الشائعة'
    def __str__(self): return self.question

class Testimonial(OrderedActive):
    name = models.CharField('الاسم', max_length=100)
    city = models.CharField('المدينة', max_length=100)
    text = models.TextField('الرأي')
    rating = models.PositiveSmallIntegerField('التقييم', default=5, validators=[MinValueValidator(1), MaxValueValidator(5)])
    is_example = models.BooleanField('مثال توضيحي', default=False)
    class Meta(OrderedActive.Meta):
        verbose_name = 'رأي عميل'
        verbose_name_plural = 'آراء العملاء'

class ContactMessage(models.Model):
    name = models.CharField('الاسم', max_length=120)
    email = models.EmailField('البريد')
    message = models.TextField('الرسالة', max_length=5000)
    is_read = models.BooleanField('مقروءة', default=False)
    admin_notes = models.TextField('ملاحظات داخلية', blank=True)
    created_at = models.DateTimeField('التاريخ', auto_now_add=True)
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'رسالة'
        verbose_name_plural = 'رسائل التواصل'
    def __str__(self): return self.name

def order_number(): return 'KH-' + uuid.uuid4().hex[:12].upper()

class Order(models.Model):
    STATUS = [('pending','جديد'),('confirmed','مؤكد'),('preparing','قيد التحضير'),('shipped','قيد التوصيل'),('delivered','تم التسليم'),('cancelled','ملغى')]
    number = models.CharField('رقم الطلب', max_length=30, unique=True, default=order_number, editable=False)
    idempotency_key = models.UUIDField(unique=True, editable=False)
    request_fingerprint = models.CharField(max_length=64, editable=False)
    first_name = models.CharField('الاسم', max_length=100)
    last_name = models.CharField('اللقب', max_length=100)
    phone = models.CharField('الهاتف', max_length=30)
    wilaya = models.ForeignKey(Wilaya, on_delete=models.PROTECT, verbose_name='الولاية')
    wilaya_name = models.CharField('اسم الولاية عند الطلب', max_length=100)
    commune = models.CharField('البلدية', max_length=150)
    address = models.CharField('العنوان', max_length=500, blank=True)
    delivery_method = models.CharField('نوع التوصيل', max_length=10, choices=[('home','المنزل'),('office','المكتب')])
    notes = models.TextField('ملاحظات العميل', max_length=500, blank=True)
    admin_notes = models.TextField('ملاحظات داخلية', blank=True)
    status = models.CharField('الحالة', max_length=20, choices=STATUS, default='pending')
    subtotal = models.DecimalField('المنتجات', **MONEY)
    shipping = models.DecimalField('التوصيل', **MONEY)
    discount = models.DecimalField('الخصم', default=0, **MONEY)
    total = models.DecimalField('الإجمالي', **MONEY)
    is_paid = models.BooleanField('تم استلام المبلغ', default=False)
    created_at = models.DateTimeField('تاريخ الطلب', auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'طلب'
        verbose_name_plural = 'الطلبات'
    def __str__(self): return f'{self.number} — {self.first_name} {self.last_name}'

class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.SET_NULL)
    pack = models.ForeignKey(Pack, null=True, blank=True, on_delete=models.SET_NULL)
    product_name = models.CharField('المنتج', max_length=200)
    variant_label = models.CharField('الخيار', max_length=150)
    sku = models.CharField('رمز المخزون', max_length=100)
    unit_price = models.DecimalField('السعر عند الطلب', **MONEY)
    quantity = models.PositiveIntegerField('العدد', validators=[MinValueValidator(1)])
    line_total = models.DecimalField('المجموع', **MONEY)
    class Meta:
        verbose_name = 'محتوى طلب'
        verbose_name_plural = 'محتويات الطلب'
