# WoodFlow — Smart Furniture Factory Website & Operations System

WoodFlow is a Django application for a real furniture factory workflow. It combines a bilingual public storefront, product catalogue, customer accounts, a multi-item basket, orders, factory decisions, customer messages, customer support, design assistance, editable website content, and an in-site administration workspace.

## Requirements

- Python 3.11 or later (64-bit recommended)
- Internet access for installing the Python packages the first time
- Django 5.2.x, Pillow, and python-dotenv (installed from `requirements.txt`)

## Windows setup

1. Extract the project folder.
2. Run `SETUP_FIRST_TIME.bat` once.
3. Run `RUN_WOODFLOW.bat` to start the local website.
4. Open `http://127.0.0.1:8000/`.
5. Sign in with the first-install owner credentials: `woodflow` / `woodflow`.

The first owner account is bootstrapped automatically. Change its default password immediately after first login. Create the second full administrator from the in-site Accounts & Access page. The website limits full administrator accounts to **two**. Do not share those accounts with employees.

## Employee permissions

Employees are not full administrators. The owner assigns each employee one workspace:

- **Order Operations:** review orders, message customers, and make the factory decision allowed by the order's current state. Employees cannot edit the full order record or account/payment details.
- **Customer Support:** manage only support tickets assigned or available to the support team.
- **Product Catalogue:** add and maintain products and categories only.

These permissions are enforced in the Django views, not only by hiding navigation links. Only the two full administrators can manage accounts, change employee roles, edit website content and social links, maintain FAQ/chatbot answers, update style questions, or manage the inspiration library.

## Customer purchase flow

- Customers can browse the public site without an account. The basket is visible, but opening it, adding products, or placing an order requires a customer account. Guests are prompted to sign in or register.
- A product has a separate detail page and a separate options page. Customers choose **Add to basket** or **Buy now**, then select the product options offered by the factory.
- The factory controls the available colours, materials, and standard sizes. No size is invented by the system. Customers can provide custom length and width together.
- Multiple products can be submitted in one order. Additional products can be attached to an order only while it is waiting for factory confirmation. Once confirmed, customer edits and cancellation are locked.
- The factory decision flow is **New / Waiting for Factory → Confirmed, Cancelled, or Delivered**.
- Cash and Visa / bank card are payment-method choices. A real card gateway is not included; a card selection does not charge a card or mark an order paid.

## Website content managed inside the site

The two full administrators can edit the About WoodFlow page, How to Order instructions, footer text, contact details, Facebook, Instagram, WhatsApp, TikTok and YouTube links, FAQs and chatbot keywords, Discover Your Style questions, and design-library entries. These settings are shown on the public website in the footer or their related pages.

Raw-material warehouse pages remain removed from the website navigation and employee workspaces. Finished-product stock is now managed directly on each catalogue product: the factory enters the number of ready units, customer orders reserve that quantity automatically, cancelled unfulfilled orders return it, and the owner / order / catalogue team receive an in-site alert when stock reaches zero. A movement ledger records opening counts, adjustments, reservations and releases. Legacy database structures are retained to avoid destructive removal of existing records.

## Useful pages

- Home: `/`
- Furniture catalogue: `/products/`
- Design assistant: `/design-assistant/`
- Design image library: `/design-library/`
- How to Order: `/how-to-order/`
- About WoodFlow: `/about/`
- Customer orders: `/my-orders/`
- In-site owner workspace: `/manager/` or `/site-admin/`
- Staff sign-in: `/staff/login/` (redirects to the unified sign-in form)

## Validation commands

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test store
```

The package does not contain a production database, customer records, product photos, or local environment secrets. Back up the live database and media folder before applying migrations or replacing a running installation. Review deployment settings, secrets, static-file handling, and database configuration before exposing the service publicly.


## Latest customer and admin refinements

Customers can reply to factory messages from the order details page. Product options are revalidated on the server before checkout: the customer must choose one factory size or supply both custom dimensions, with any factory-provided colour and material choices also completed. Duplicate products are blocked in the basket and when attaching basket lines to a pending order.

The homepage no longer displays catalogue products or category cards in its hero. It uses a furniture-inspired decorative showroom illustration; catalogue products remain on the Furniture page. The in-site manager pages use the selected Arabic or English language, and administration pages include back navigation. The interface-only portion does not add database fields; migration `0022` separately adds delivery coverage fields and removes the four supplementary Discover Your Style prompts.


## Final conversation and storefront polish

The homepage hero uses a photographic furniture interior instead of product cards. The legacy basket-add endpoint routes customers back to the separate product-options page whenever a submitted option is missing or invalid. Language switching updates both the document and body direction; the extra “current language” header pill has been removed.


## Initial owner account

On first setup, `SETUP_FIRST_TIME.bat` runs `bootstrap_woodflow_admin`. It creates the owner account only on a fresh installation: username `woodflow`, password `woodflow`. It never resets an existing password or recreates a renamed owner when another full administrator already exists. **Change the default password immediately after first login and before any public deployment.** This default is intentionally only a first-install bootstrap credential. The owner can create the second full administrator and limited employee/customer accounts inside Website Administration.

## Delivery areas and fees

After migrations, setup imports a bundled, curated list of 27 governorates and 230 customer-friendly delivery areas with `python manage.py import_woodflow_delivery_areas`; this import works offline. The user-provided PDF is the reference for its 185 named centers across 22 governorates, with a smaller set of clearly named urban zones supplementing the remaining governorates and the urban-only governorates. The customer-facing labels omit administrative prefixes such as “قسم” and “مركز”. In Website Administration → Delivery Areas, select one or more rows and remove them from new address selections, or mark an area as covered / outside coverage and enter its fee. Removed areas remain attached to historical orders and saved addresses. All new areas start outside coverage and delivery fees remain blank until the owner enters them.

New customer orders show an initial expected delivery window of 10 days. When factory staff confirm an order, they must enter the exact promised delivery date; the customer is notified and sees it in their order details. This also applies when one of the two full administrators changes the order directly from its full-edit screen.

Delivery-area source notes and upstream data attribution: `EGYPT_ADMIN_DIVISIONS_SOURCE.md`.


## Finished product stock

Each product has a required finished-goods stock count in Add / Edit Product. When a customer submits an order, the requested units are reserved against that product inside a database transaction to prevent overselling. If an unfulfilled order is cancelled, the reserved units return to stock. Confirmed or delivered orders keep the stock deduction. When a reservation takes a product from a positive balance to zero, an in-site stock alert is sent to the two owner accounts and Product Catalogue staff. Migration `0024_initialise_legacy_product_stock` moves pre-existing unknown (`NULL`) stock counts to zero, so old products cannot be sold until the factory physically counts them and enters the real quantity in the product editor.

## Latest visual/admin update (29 Nov 2026)

The latest update adds a photographic homepage hero, a responsive bilingual footer, improved contrast for the account menu and admin navigation, bulk delivery coverage saving (all active areas enabled by default, fees left blank), one-click field saves plus Save All for website content, and factory-entered style options using the same chip editor as colour and material choices. Customer-selected styles are stored with order items.

After replacing the project files, back up the database and run:

```powershell
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py test store
```

Migration `0025_style_options_and_delivery_defaults` is required for this update. Django runtime checks were not run in the isolated build environment; install the dependencies from `requirements.txt` before testing locally.

## Online demo deployment (Render + Neon)

A separate deployment setup is included for a public demo URL:

- `render.yaml` defines the Render web service and safe environment-variable placeholders.
- `build.sh` installs packages, collects static assets, runs migrations and imports the bundled delivery areas.
- `DEPLOYMENT_GUIDE_AR.md` gives step-by-step Arabic instructions for GitHub, Neon, Render and first-owner creation.

The hosted setup uses PostgreSQL through `DATABASE_URL`; local development still defaults to SQLite when `DATABASE_URL` is absent. `DEBUG` defaults off on Render and the production `SECRET_KEY` must be supplied by the host. The hosted demo serves public uploaded product/library media from the app's local media folder; private design preview URLs remain blocked. Render's free filesystem is temporary, so uploaded images may need to be re-uploaded after a redeploy. This package does not configure a real payment gateway and is not a production factory deployment.


## Persistent hosted media

Hosted deployments require a private Cloudflare R2 bucket. Set `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID`, and `R2_SECRET_ACCESS_KEY` in the hosting provider. Uploaded product photos, design-library images, site content media and private design files use S3-compatible R2 storage with time-limited signed URLs; local development without these variables continues to use local filesystem storage. Do not delete or replace the R2 bucket when deploying code updates. See `DEPLOYMENT_GUIDE_AR.md`.
