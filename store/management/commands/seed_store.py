import json
from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction
from store import models as m

class Command(BaseCommand):
    help='Load the initial editable catalog and content without overwriting existing records.'
    @transaction.atomic
    def handle(self,*args,**options):
        data=json.loads((Path(__file__).resolve().parents[2]/'seed_data.json').read_text(encoding='utf-8'))
        for c in data['categories']:
            m.Category.objects.get_or_create(slug=c['slug'],defaults={'id':c['id'],'name':c['name'],'description':c['description'],'image_url':c['image'],'sort_order':c['id']})
        for p in data['products']:
            product,created=m.Product.objects.get_or_create(slug=p['slug'],defaults={'id':p['id'],'name':p['name'],'type':p['type'],
                'category':m.Category.objects.get(slug=p['category']['slug']),'short_description':p['shortDescription'],
                'description':p['description'],'is_featured':p.get('isFeatured',False),'is_best_seller':p.get('isBestSeller',False),'tags':p['tags']})
            if not created: continue
            for v in p['variants']:
                m.ProductVariant.objects.create(id=v['id'],product=product,sku=v['sku'],size_value=v['sizeValue'],size_unit=v['sizeUnit'],
                    price=v['price'],compare_at_price=v.get('compareAtPrice'),stock_quantity=v['stockQuantity'],is_default=v.get('isDefault',False))
            for i in p['images']: m.ProductImage.objects.create(product=product,image_url=i['src'],alt=i['alt'],is_primary=i.get('isPrimary',False))
            for a in p['attributes']: m.ProductAttribute.objects.create(product=product,**a)
        category,_=m.Category.objects.get_or_create(slug='natural-products',defaults={'name':'منتجات طبيعية','description':'اختيارات طبيعية للعناية اليومية','image_url':'/images/placeholders/natural.svg','sort_order':6})
        for slug,name,price,description in [('bamboo-toothbrush','فرشاة أسنان من الخيزران',450,'فرشاة بمقبض من الخيزران للعناية اليومية بالأسنان.'),('natural-miswak','سواك طبيعي',250,'عود سواك طبيعي. يُحفظ نظيفاً وجافاً بين الاستخدامات.')]:
            product,created=m.Product.objects.get_or_create(slug=slug,defaults={'name':name,'category':category,'type':'natural','short_description':description,'description':description,'tags':['طبيعي','عناية','سواك' if 'miswak' in slug else 'فرشاة أسنان']})
            if created:
                m.ProductVariant.objects.create(product=product,sku=slug.upper(),label='قطعة واحدة',size_value=1,size_unit='piece',price=price,stock_quantity=20,is_default=True)
                m.ProductImage.objects.create(product=product,image_url='/images/placeholders/natural.svg',alt=name,is_primary=True)
        for p in data['packs']:
            pack,created=m.Pack.objects.get_or_create(slug=p['slug'],defaults={'id':p['id'],'name':p['name'],'description':p['description'],'image_url':p['image'],'price':p['price'],'original_price':p['originalPrice'],'stock_quantity':p['stockQuantity']})
            if created:
                for item in p['items']: m.PackItem.objects.create(pack=pack,**item)
        for w in data['wilayas']:
            m.Wilaya.objects.get_or_create(code=w['code'],defaults={'name':w['name'],'home_delivery_price':w['homeDeliveryPrice'],'office_delivery_price':w['officeDeliveryPrice']})
        m.SiteSettings.objects.get_or_create(pk=1,defaults={'announcement':'توصيل لكل الولايات • الدفع عند الاستلام • منتجات مختارة بعناية',
            'hero_description':'عسل طبيعي ومنتجات مختارة من الخلية، نهتم بجودتها من المصدر إلى التعبئة.',
            'footer_text':'من خيرات الطبيعة الجزائرية، منتجات طبيعية نختارها لكم بعناية.',
            'working_hours':'السبت – الخميس، 09:00 – 17:00','seo_title':'رحيق الخلية | منتجات طبيعية ومنتجات الخلية',
            'seo_description':'اكتشف العسل الطبيعي ومنتجات الخلية والعناية الطبيعية. الدفع عند الاستلام.',
            'terms':'يُراجَع توفر المنتجات وبيانات التوصيل مع العميل لتأكيد الطلب. الدفع عند الاستلام.',
            'shipping_policy':'تُحسب رسوم التوصيل حسب الولاية ونوع التوصيل عند إتمام الطلب.'})
        nav=[('الرئيسية','/'),('المتجر','/shop'),('العسل الطبيعي','/category/honey'),('منتجات طبيعية','/category/natural-products'),('الخلطات','/category/blends'),('الباقات','/packs'),('من نحن','/about'),('تواصل معنا','/contact')]
        for index,(label,url) in enumerate(nav): m.NavigationLink.objects.get_or_create(url=url,defaults={'label':label,'sort_order':index})
        m.ContentSection.objects.get_or_create(key='hero',defaults={'title':'الواجهة الرئيسية','sort_order':0})
        sections=[('categories','تسوّق حسب الفئة','اكتشف خيرات الخلية',''),('bestsellers','من الخلية إلى مائدتك','الأكثر طلباً',''),
            ('why','لماذا تختارنا؟','الجودة تبدأ من المصدر.','نختار منتجاتنا بعناية، ونهتم بطريقة حفظها وتعبئتها.'),
            ('blends','خلطات مختارة','حين تتكامل خيرات الطبيعة',''),('story','حكايتنا من الأرض','وراء كل قطرة، حكاية من الطبيعة.','في رحيق الخلية، يجمعنا شغف بمنتجات النحل وتنوّع الطبيعة الجزائرية. نؤمن أن المنتج الطيب يبدأ من مصدره، ويصل إلى مائدتك بعناية.\n\nمن اختيار المنتجات إلى حفظها وتعبئتها، نهتم بالتفاصيل الصغيرة التي تصنع تجربة تستحق أن تشاركها مع من تحب.'),
            ('packs','تركيبات مختارة للحظات أحلى','باقات مميزة',''),('testimonials','آراء العملاء','كلمات من محبّي الخلية',''),
            ('faq','كل ما تود معرفته','أسئلتكم، بكل وضوح.','نساعدك على الاختيار بكل اطمئنان.'),
            ('about','حكايتنا من الأرض','من الخلية إلى بيتك','في رحيق الخلية، يجمعنا شغف بمنتجات النحل وتنوّع الطبيعة الجزائرية.\n\nمن اختيار المنتجات إلى حفظها وتعبئتها، نهتم بالتفاصيل التي تصنع تجربة تستحق مشاركتها.'),
            ('contact','نحن هنا من أجلك','يسعدنا أن نسمع منك','سؤال عن منتج؟ تحتاج إلى مساعدة في اختيارك؟ نحن هنا من أجلك.')]
        for index,(key,eyebrow,title,body) in enumerate(sections):
            m.ContentSection.objects.get_or_create(key=key,defaults={'eyebrow':eyebrow,'title':title,'body':body,'image_url':'/images/about/apiary.webp' if key in ['story','about'] else '', 'sort_order':index})
        values=[('trust','منتجات طبيعية مختارة','','leaf'),('trust','الدفع عند الاستلام','','wallet'),('trust','توصيل لكل الولايات','','truck'),('trust','تغليف آمن ومحكم','','package'),
            ('why','منتجات طبيعية مختارة','اختيارات بسيطة، ومكونات نعتز بها.','leaf'),('why','تغليف آمن ومحكم','عناية بكل عبوة، حتى تصل إليك.','package'),('why','توصيل إلى بابك','اختر التوصيل للمنزل أو المكتب.','truck'),('why','نحن هنا من أجلك','نجيب عن أسئلتك ونساعدك في الاختيار.','flower'),
            ('about','من مصدر نعرفه','نهتم بأصل المنتجات وتفاصيلها.','leaf'),('about','العناية في كل مرحلة','الحفظ والتعبئة جزء من تجربتك.','package'),('about','هوية من أرضنا','تلهمنا الطبيعة الجزائرية بتنوعها.','heart')]
        for index,(group,title,body,icon) in enumerate(values): m.ValueItem.objects.get_or_create(group=group,title=title,defaults={'body':body,'icon':icon,'sort_order':index})
        for index,f in enumerate(data['faqs']):
            f['answer']=f['answer'].replace('تتضمن النسخة التجريبية خيارات توصيل إلى 58 ولاية، للمنزل أو مكتب التوصيل. تُراجع التغطية والأسعار مع المتجر قبل الإطلاق.','تظهر الولايات المتاحة وأسعار التوصيل عند إتمام الطلب. اختر التوصيل للمنزل أو مكتب التوصيل.')
            m.FAQ.objects.get_or_create(question=f['question'],defaults={'category':f['category'],'answer':f['answer'],'sort_order':index})
        for t in data['testimonials']: m.Testimonial.objects.get_or_create(name=t['name'],city=t['city'],defaults={'text':t['text'],'is_example':True})
        self.stdout.write(self.style.SUCCESS('Seed complete. Existing admin edits were preserved. Prices, stock, contact details and policies must be reviewed by the owner.'))
