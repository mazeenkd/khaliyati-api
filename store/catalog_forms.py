"""Forms shared by the catalog editor and the stock list."""
import re
from uuid import uuid4

from django import forms
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.utils.text import slugify

from . import models as m


def available_slug(instance, name):
    model = type(instance)
    limit = model._meta.get_field('slug').max_length
    base = slugify(name, allow_unicode=True) or model._meta.model_name
    existing = model.objects.exclude(pk=instance.pk)
    candidate = base[:limit]
    number = 2
    while existing.filter(slug=candidate).exists():
        suffix = f'-{number}'
        candidate = base[:limit - len(suffix)] + suffix
        number += 1
    return candidate


class CatalogForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.label_suffix = ''
        if 'slug' in self.fields:
            self.fields['slug'].required = False
            self.fields['slug'].widget.attrs['placeholder'] = 'يُنشأ تلقائيًا من الاسم'
        for name in ('price', 'compare_at_price', 'original_price', 'size_value', 'stock_quantity'):
            if name in self.fields:
                self.fields[name].widget.attrs['inputmode'] = 'numeric' if name == 'stock_quantity' else 'decimal'

    def clean_slug(self):
        return self.cleaned_data['slug'] or self.instance.slug or available_slug(
            self.instance, self.cleaned_data.get('name', '')
        )


class CategoryForm(CatalogForm):
    class Meta:
        model = m.Category
        fields = '__all__'
        labels = {'image': 'صورة الفئة', 'name': 'اسم الفئة'}


class SearchTags(forms.CharField):
    def prepare_value(self, value):
        return '، '.join(value) if isinstance(value, list) else value

    def to_python(self, value):
        if isinstance(value, list):
            return value
        words = re.split(r'[,،\n]', value or '')
        return list(dict.fromkeys(word.strip() for word in words if word.strip()))


def category_type(category):
    types = {'blends': 'blend', 'natural-products': 'natural'}
    return types.get(category.slug, category.slug.replace('-', '_'))[:80]


class ProductForm(CatalogForm):
    tags = SearchTags(label='كلمات البحث', required=False,
                      widget=forms.TextInput(attrs={'placeholder': 'عسل، سدر، جبلي'}))

    class Meta:
        model = m.Product
        fields = '__all__'
        labels = {'name': 'اسم المنتج', 'is_active': 'عرض المنتج في المتجر',
                  'short_description': 'وصف قصير', 'is_featured': 'عرض في قسم الخلطات'}
        widgets = {'short_description': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'category' in self.fields:
            self.fields['category'].empty_label = 'اختر الفئة'
        if 'type' in self.fields:
            field = self.fields['type']
            field.required = False
            field.help_text = ''
            field.widget.attrs['placeholder'] = 'يُحدّد من الفئة'
            if not self.instance.pk:
                self.initial['type'] = ''
        if 'short_description' in self.fields:
            self.fields['short_description'].required = False
            self.fields['short_description'].widget.attrs['placeholder'] = 'ما الذي يميّز هذا المنتج؟'

    def clean(self):
        data = super().clean()
        category = data.get('category')
        if category:
            category_changed = self.instance.pk and category.pk != self.instance.category_id
            if not data.get('type') or (
                category_changed and data['type'] == category_type(self.instance.category)
            ):
                data['type'] = category_type(category)
        if not data.get('short_description'):
            data['short_description'] = data.get('description', '')[:500]
        return data


class StockForm(CatalogForm):
    """Keep sales made after a form was opened when saving other fields."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and 'stock_quantity' in self.fields:
            self.fields['stock_quantity'].show_hidden_initial = True

    def clean_stock_quantity(self):
        quantity = self.cleaned_data['stock_quantity']
        if not self.instance.pk:
            return quantity
        current = self.instance.stock_quantity
        previous = self.data.get(self.add_initial_prefix('stock_quantity'))
        if previous is not None and str(current) != previous:
            if str(quantity) == previous:
                return current
            raise ValidationError(
                'تغيّر المخزون أثناء التعديل. الكمية الحالية %(count)s. حدّث الصفحة قبل تعديلها.',
                params={'count': current},
            )
        return quantity


class VariantForm(StockForm):
    class Meta:
        model = m.ProductVariant
        fields = '__all__'
        labels = {'product': 'المنتج', 'stock_quantity': 'الكمية المتوفرة', 'size_value': 'الحجم أو العدد',
                  'label': 'اسم مخصص', 'is_default': 'الخيار الأول', 'compare_at_price': 'السعر قبل الخصم'}
        help_texts = {'label': '', 'size_unit': ''}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'price' in self.fields:
            self.fields['price'].widget.attrs['placeholder'] = '0'
        if 'sku' in self.fields:
            self.fields['sku'].required = False
            self.fields['sku'].widget.attrs['placeholder'] = 'يُنشأ تلقائيًا'
        if 'size_unit' in self.fields:
            units = {'piece': 'قطعة', 'g': 'غرام', 'kg': 'كيلوغرام', 'ml': 'ملليلتر', 'l': 'لتر'}
            current = self.instance.size_unit
            if current:
                units.setdefault(current, current)
            if self.is_bound:
                submitted = self.data.get(self.add_prefix('size_unit'))
                if submitted:
                    units.setdefault(submitted, submitted)
            self.fields['size_unit'].widget = forms.Select(choices=units.items())
        if 'label' in self.fields:
            self.fields['label'].widget.attrs['placeholder'] = 'مثلاً ناعم أو خشن'

    def clean_sku(self):
        return self.cleaned_data['sku'] or self.instance.sku or f'AM-{uuid4().hex[:12].upper()}'

    def clean(self):
        data = super().clean()
        if (data.get('is_default') and data.get('product')
                and not isinstance(self.fields['product'], forms.models.InlineForeignKeyField)):
            if data['product'].variants.filter(is_default=True).exclude(pk=self.instance.pk).exists():
                self.add_error('is_default', 'غيّر الخيار الأول من صفحة المنتج.')
        # The quick editor omits the previous price. Report discount errors on
        # the editable price instead of attaching them to a missing field.
        if 'compare_at_price' not in self.fields and 'price' in data:
            old = self.instance.compare_at_price
            if old is not None and data['price'] > old:
                self.add_error('price', 'عدّل السعر قبل الخصم من صفحة الخيار أولًا.')
        return data


class VariantInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        selected = [
            form for form in self.forms
            if form.cleaned_data.get('is_default') and not form.cleaned_data.get('DELETE')
        ]
        if len(selected) > 1:
            raise ValidationError('حدّد خيارًا واحدًا فقط ليظهر أولًا.')

    def save(self, commit=True):
        # Release the old unique flag before saving a different option.
        if commit:
            for form in self.initial_forms:
                if form.initial.get('is_default') and (
                    not form.cleaned_data.get('is_default') or form.cleaned_data.get('DELETE')
                ):
                    self.get_queryset().filter(pk=form.instance.pk).update(is_default=False)
        return super().save(commit)


class ImageForm(CatalogForm):
    class Meta:
        model = m.ProductImage
        fields = '__all__'
        labels = {'image': 'صورة المنتج'}


class PackForm(StockForm):
    class Meta:
        model = m.Pack
        fields = '__all__'
        labels = {'name': 'اسم الباقة', 'image': 'صورة الباقة'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'original_price' in self.fields:
            self.fields['original_price'].required = False
            self.fields['original_price'].widget.attrs['placeholder'] = 'اختياري'
            if self.instance.pk and self.instance.original_price == self.instance.price:
                self.initial['original_price'] = None

    def clean(self):
        data = super().clean()
        price = data.get('price')
        if price is None:
            return data
        if 'original_price' in self.fields:
            if data.get('original_price') is None:
                data['original_price'] = price
        elif self.instance.price == self.instance.original_price:
            self.instance.original_price = price
        elif price > self.instance.original_price:
            self.add_error('price', 'عدّل السعر قبل الخصم من صفحة الباقة أولًا.')
        return data
