import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F
from rest_framework.exceptions import APIException, ValidationError
from .models import Order, OrderItem, ProductVariant, Pack, Wilaya

class Conflict(APIException):
    status_code = 409
    default_detail = 'تعارض في الطلب. حدّث السلة وحاول مجدداً.'

def label_for(variant):
    units = {'g':'غ','kg':'كغ','ml':'مل','l':'لتر','piece':'قطعة'}
    return variant.label or f'{variant.size_value.normalize():f} {units.get(variant.size_unit, variant.size_unit)}'

def order_receipt(order):
    return {'number':order.number, 'subtotal':order.subtotal, 'shipping':order.shipping,
        'discount':order.discount, 'total':order.total,
        'itemCount':sum(item.quantity for item in order.items.all()),
        'createdAt':order.created_at.isoformat(), 'isMock':False, 'status':order.status}

def create_order(data):
    customer = data['customer']
    lines = defaultdict(int)
    for line in data['items']:
        lines[(line['kind'], line['id'])] += line['quantity']
    normalized = {'customer':customer, 'items':sorted((kind,pk,qty) for (kind,pk),qty in lines.items())}
    fingerprint = hashlib.sha256(json.dumps(normalized,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    with transaction.atomic():
        existing = Order.objects.filter(idempotency_key=data['idempotencyKey']).first()
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise Conflict('مفتاح الطلب مستخدم لبيانات مختلفة.')
            return existing, False
        try:
            wilaya = Wilaya.objects.get(code=customer['wilaya'], is_active=True)
        except Wilaya.DoesNotExist:
            raise ValidationError({'customer':{'wilaya':'التوصيل غير متاح لهذه الولاية.'}})
        shipping = wilaya.home_delivery_price if customer['deliveryMethod']=='home' else wilaya.office_delivery_price
        order = Order.objects.create(idempotency_key=data['idempotencyKey'],request_fingerprint=fingerprint,
            first_name=customer['firstName'],last_name=customer['lastName'],phone=customer['phone'],
            wilaya=wilaya,wilaya_name=wilaya.name,commune=customer['commune'],address=customer.get('address',''),
            delivery_method=customer['deliveryMethod'],notes=customer.get('notes',''),
            subtotal=0,shipping=shipping,total=0)
        subtotal = Decimal('0')
        for (kind,pk),quantity in sorted(lines.items()):
            if quantity > 99:
                raise ValidationError({'items':'الحد الأقصى 99 لكل خيار.'})
            if kind=='product':
                try:
                    variant = ProductVariant.objects.select_for_update().select_related('product__category').get(
                        pk=pk,is_active=True,product__is_active=True,product__category__is_active=True)
                except ProductVariant.DoesNotExist:
                    raise ValidationError({'items':'أحد المنتجات غير متاح. حدّث السلة.'})
                affected = ProductVariant.objects.filter(pk=pk,stock_quantity__gte=quantity).update(stock_quantity=F('stock_quantity')-quantity)
                name,label,sku,price=variant.product.name,label_for(variant),variant.sku,variant.price
                item_data={'variant':variant}
            else:
                try: pack=Pack.objects.select_for_update().get(pk=pk,is_active=True)
                except Pack.DoesNotExist: raise ValidationError({'items':'إحدى الباقات غير متاحة.'})
                affected = Pack.objects.filter(pk=pk,stock_quantity__gte=quantity).update(stock_quantity=F('stock_quantity')-quantity)
                name,label,sku,price=pack.name,'باقة كاملة',f'PACK-{pack.pk}',pack.price
                item_data={'pack':pack}
            if not affected: raise Conflict(f'الكمية المطلوبة من {name} غير متوفرة.')
            line_total=price*quantity
            OrderItem.objects.create(order=order,product_name=name,variant_label=label,sku=sku,
                unit_price=price,quantity=quantity,line_total=line_total,**item_data)
            subtotal += line_total
        order.subtotal=subtotal
        order.total=subtotal+shipping
        order.save(update_fields=['subtotal','total'])
        return order, True

ALLOWED_TRANSITIONS = {
    'pending': {'confirmed','cancelled'}, 'confirmed': {'preparing','cancelled'},
    'preparing': {'shipped','cancelled'}, 'shipped': {'delivered','cancelled'},
    'delivered': set(), 'cancelled': set(),
}

@transaction.atomic
def transition_order(order_id,status,notes=None,is_paid=None):
    order=Order.objects.select_for_update().get(pk=order_id)
    if status!=order.status:
        if status not in ALLOWED_TRANSITIONS[order.status]:
            raise DjangoValidationError('تغيير الحالة غير مسموح. اتبع مراحل الطلب أو ألغِ الطلب غير المسلّم.')
        if status=='cancelled':
            for item in order.items.select_related('variant','pack'):
                if item.variant_id:
                    ProductVariant.objects.filter(pk=item.variant_id).update(stock_quantity=F('stock_quantity')+item.quantity)
                if item.pack_id:
                    Pack.objects.filter(pk=item.pack_id).update(stock_quantity=F('stock_quantity')+item.quantity)
        order.status=status
    if notes is not None: order.admin_notes=notes
    if is_paid is not None: order.is_paid=is_paid
    order.save(update_fields=['status','admin_notes','is_paid','updated_at'])
    return order
