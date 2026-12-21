from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import Category, Pack, Product, ProductVariant


@override_settings(SECURE_SSL_REDIRECT=False)
class CatalogAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('merchant'))
        self.category = Category.objects.create(name='عسل', slug='honey')

    def product_data(self):
        return {
            'name': 'عسل السدر', 'category': self.category.pk, 'is_active': 'on',
            'tags': 'سدر، جبلي, سدر', 'sort_order': 0,
            'variants-TOTAL_FORMS': 1, 'variants-INITIAL_FORMS': 0,
            'variants-0-price': '900', 'variants-0-stock_quantity': '8',
            'variants-0-size_value': '250', 'variants-0-size_unit': 'g',
            'variants-0-is_active': 'on',
            'images-TOTAL_FORMS': 1, 'images-INITIAL_FORMS': 0,
            'images-0-image_url': '/images/honey.webp', 'images-0-is_active': 'on',
            'images-0-sort_order': '0',
            'attributes-TOTAL_FORMS': 0, 'attributes-INITIAL_FORMS': 0,
            '_save': '1',
        }

    def test_arabic_product_and_duplicate_have_distinct_links_and_codes(self):
        for suffix in ('', '-2'):
            response = self.client.post('/admin/store/product/add/', self.product_data())
            self.assertEqual(response.status_code, 302)
            product = Product.objects.get(slug='عسل-السدر' + suffix)
            self.assertEqual(product.tags, ['سدر', 'جبلي'])
            self.assertEqual(product.type, 'honey')
            self.assertTrue(product.images.get().is_primary)
            self.assertTrue(product.variants.get().is_default)
        codes = ProductVariant.objects.values_list('sku', flat=True)
        self.assertEqual(len(set(codes)), 2)
        self.assertNotIn('', codes)
        self.assertEqual(len(self.client.get('/api/products/').data), 2)

    def test_missing_price_rejects_the_whole_product(self):
        data = self.product_data()
        data['variants-0-price'] = ''
        data['variants-0-compare_at_price'] = '1000'
        response = self.client.post('/admin/store/product/add/', data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.exists())

    def test_stock_changes_during_edit(self):
        self.client.post('/admin/store/product/add/', self.product_data())
        variant = ProductVariant.objects.get()
        # An order arrived after the merchant opened the stock editor.
        ProductVariant.objects.update(stock_quantity=6)
        data = {
            'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1,
            'form-0-id': variant.pk, 'form-0-price': '910', 'form-0-is_active': 'on',
            'initial-form-0-stock_quantity': 8, 'form-0-stock_quantity': 8, '_save': '1',
        }
        url = '/admin/store/productvariant/'
        self.assertEqual(self.client.post(url, data).status_code, 302)
        variant.refresh_from_db()
        self.assertEqual((variant.stock_quantity, variant.price), (6, 910))
        data['form-0-stock_quantity'] = 9
        ProductVariant.objects.update(stock_quantity=0)
        response = self.client.post(url + '?stock=ready', data)
        self.assertContains(response, 'تغيّر المخزون')
        self.assertContains(response, 'عسل السدر')
        variant.refresh_from_db()
        self.assertEqual(variant.stock_quantity, 0)

    def test_pack_price_without_discount_and_category_name_only(self):
        self.client.post('/admin/store/category/add/', {'name': 'عناية يومية', 'sort_order': 0})
        self.assertTrue(Category.objects.filter(slug='عناية-يومية').exists())
        data = {'name': 'باقة الصيف', 'sort_order': 0, 'price': '1600', 'stock_quantity': 3,
                'items-TOTAL_FORMS': 0, 'items-INITIAL_FORMS': 0}
        self.assertEqual(self.client.post('/admin/store/pack/add/', data).status_code, 302)
        pack = Pack.objects.get()
        self.assertEqual(pack.slug, 'باقة-الصيف')
        self.assertEqual(pack.original_price, pack.price)

    def test_edit_sizes_and_move_the_default_without_replacing_codes(self):
        self.client.post('/admin/store/product/add/', self.product_data())
        product = Product.objects.get()
        first = product.variants.get()
        second = product.variants.create(sku='second', price=1200, size_unit='kg')
        url = f'/admin/store/product/{product.pk}/change/'
        data = self.product_data()
        data.update({
            'name': 'عسل السدر الجديد', 'variants-INITIAL_FORMS': 2, 'variants-TOTAL_FORMS': 2,
            'variants-0-id': first.pk, 'variants-1-id': second.pk,
            'variants-1-size_unit': 'kg', 'variants-1-size_value': '1',
            'variants-1-price': '1200', 'variants-1-stock_quantity': '3',
            'variants-1-is_default': 'on', 'variants-1-is_active': 'on',
            'images-INITIAL_FORMS': 1, 'images-0-id': product.images.get().pk,
            'images-0-is_primary': 'on',
        })
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(product.variants.get(is_default=True).pk, second.pk)
        del data['variants-1-is_default']
        data['variants-0-is_default'] = 'on'
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(product.variants.get(is_default=True).sku, first.sku)
        self.assertEqual(Product.objects.get().slug, product.slug)

    def test_quick_edit_rejects_price_above_discount_reference(self):
        self.client.post('/admin/store/product/add/', self.product_data())
        variant = ProductVariant.objects.get()
        ProductVariant.objects.update(compare_at_price=1000)
        data = {
            'form-TOTAL_FORMS': 1, 'form-INITIAL_FORMS': 1,
            'form-0-id': variant.pk, 'form-0-price': '1200', 'form-0-is_active': 'on',
            'initial-form-0-stock_quantity': 8, 'form-0-stock_quantity': 8, '_save': '1',
        }
        self.assertContains(self.client.post('/admin/store/productvariant/', data), 'عدّل السعر')
        self.assertEqual(ProductVariant.objects.get().price, 900)

    def test_invalid_bulk_price_keeps_other_rows_and_quantities_intact(self):
        first = Pack.objects.create(name='First', slug='first', price=100, original_price=100, stock_quantity=2)
        second = Pack.objects.create(name='Second', slug='second', price=100, original_price=110, stock_quantity=1)
        data = {'form-TOTAL_FORMS': 2, 'form-INITIAL_FORMS': 2, '_save': '1'}
        for i, pack in enumerate((first, second)):
            data.update({
                f'form-{i}-id': pack.pk, f'form-{i}-price': 120, f'form-{i}-is_active': 'on',
                f'initial-form-{i}-stock_quantity': pack.stock_quantity,
                f'form-{i}-stock_quantity': 3, f'form-{i}-sort_order': 0,
            })
        url = '/admin/store/pack/'
        self.assertContains(self.client.post(url, data), 'عدّل السعر')
        first.refresh_from_db()
        self.assertEqual((first.price, first.stock_quantity), (100, 2))
        data['form-1-price'] = 105
        self.assertEqual(self.client.post(url, data).status_code, 302)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.price, first.original_price, first.stock_quantity), (120, 120, 3))
        self.assertEqual((second.price, second.original_price, second.stock_quantity), (105, 110, 3))
