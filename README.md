# Khaliyati API

Django REST API and Arabic admin dashboard for the storefront in `D:/khaliyati`.

## Run locally (PowerShell)

```powershell
cd D:\khaliyati-api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set DEBUG=True and generate a private SECRET_KEY in .env.
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_store
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Dashboard: http://127.0.0.1:8000/admin/ . The initial local admin username is `admin` if provisioned during setup. Its randomly generated initial password is stored only in `.admin-initial-password`; change it in the admin after first login. No default password is committed. Additional staff accounts and role-based model permissions are managed under Users and Groups.

## Dashboard

- Categories: add, rename, reorder, publish/hide and upload imagery. No category limit or fixed list.
- Products: editable type, category, descriptions, tags, promotion flags and ordering. Inline images, attributes and variants. Any type string is accepted; variants support custom labels and units (g, kg, ml, piece, etc.).
- Stock/prices: editable per variant. Prices in DZD. Pack inventory is independent from individual-product inventory.
- Packs: pricing, stock, image and editable contents.
- Orders: customer/shipping details, product/price snapshots, internal notes, paid marker, and state transitions. New → confirmed → preparing → shipped → delivered. Cancellation is available before delivery and restores reserved stock exactly once. Customer and monetary snapshots are read-only.
- Site settings: branding, logo, colors, hero, announcement, contacts, opening hours, legal/shipping copy and SEO.
- Content: home/about/contact sections, show/hide flags, text, photos and links; home section sort order is editable. Trust/value cards, menu links, FAQs and testimonials are editable separately.
- Messages: contact form inbox with read state and internal notes.

`seed_store` imports the original storefront plus a natural-products category, a bamboo toothbrush and a miswak stick. It preserves existing rows instead of overwriting admin edits. Seed prices, quantities, policies, contacts and illustrative photos require owner review; example testimonials remain labeled as examples.

## Public API

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health/` | Health |
| GET | `/api/products/` | Published catalog; optional `category`, `q` |
| GET | `/api/products/{slug}/` | Product details |
| GET | `/api/categories/` | Published categories |
| GET | `/api/packs/` | Published packs |
| GET | `/api/wilayas/` | Enabled locations and current shipping rates |
| GET | `/api/storefront/` | Site configuration, sections, menu, FAQs, testimonials |
| POST | `/api/orders/` | Guest COD order |
| POST | `/api/contact/` | Save a contact message |

There is no public order list or order lookup exposing customer details. Writes to catalog/content use the authenticated Django admin with CSRF protection.

```json
{
  "idempotencyKey": "e871a162-2ab5-42ec-812f-a653cf9391d6",
  "customer": {
    "firstName": "Amine", "lastName": "Example", "phone": "0555123456",
    "wilaya": 16, "commune": "Alger", "address": "12 Example Street",
    "deliveryMethod": "home", "notes": ""
  },
  "items": [{"kind": "product", "id": 100, "quantity": 1}]
}
```

For products, `id` is the **variant ID**; for packs it is the pack ID. Client-supplied prices, totals and shipping amounts are ignored. Stock is reserved transactionally using conditional database updates. Reusing the same UUID with the same normalized request returns the original receipt; reuse with different data returns 409. Retry with the same UUID after a network failure. Storefront JSON uses camelCase domain fields.

## Checks

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -m pip check
```

Local SQLite is ready to run. Set `DATABASE_ENGINE=postgresql` and database credentials for deployment/concurrent production use, then migrate. Keep `DEBUG=False`, a private `SECRET_KEY`, explicit hosts/origins, HTTPS, backups and an appropriate WSGI server. Run `collectstatic`; serve uploaded media separately from application code. Development `runserver` and Django media serving are local-only. CORS is restricted to configured frontend origins. Anonymous contact/order endpoints use per-IP application rate limits; production edge limits can complement these.

Use `manage.py check --deploy` with production settings before publishing. No deployment, payment gateway, automated email/WhatsApp sending or carrier integration is configured.
