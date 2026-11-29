# WoodFlow update notes

## Access model

- WoodFlow is designed for **two full administrators only**. First setup automatically creates the owner account `woodflow` / `woodflow`; the second administrator can be created from the in-site Accounts & Access page. The site form will not create a third full administrator. Change the default password immediately after first login.
- Employees are not full administrators. Each employee receives exactly one workspace: Order Operations, Customer Support, or Product Catalogue. Server-side checks enforce these boundaries; hiding a menu item is not the security control.
- Order employees may review orders, send messages to customers, and submit the factory decision permitted by the current order state. They cannot edit the full order record, accounts, payment data, website content, or settings.
- Support employees can work only on support tickets. Catalogue employees can maintain products and categories only.
- Only one of the two full administrators can create accounts, change employee roles, manage the site pages/social links, FAQ/chatbot answers, design questions, and the design-image library.

## Buying flow

- The customer-facing basket is visible in the website navigation. Guests are asked to sign in or create an account before opening the basket or placing an order.
- Customers open product details, then choose Add to basket or Buy now. Both routes lead to a separate product-options page before adding the configured product.
- The factory enters its own options, colours, materials, and standard sizes. The site does not invent dimensions. Custom dimensions require both length and width.
- Customers can add multiple products into one order and append items to an existing order only while it is still awaiting factory confirmation.
- After factory confirmation, customer editing and cancellation are locked.
- Cash and bank-card are payment-method selections only until a real payment gateway is integrated; the system must not mark a card transaction as paid by itself.

## Website content

- The two full administrators can edit About WoodFlow, How to Order, footer copy, contact details, and social links from Website Administration inside the website.
- FAQs/chatbot answers and keyword phrases, style questions, and inspiration-library entries are maintained in the same in-site workspace.
- Warehouse and inventory pages are not part of the customer or employee website navigation. Legacy database records are retained to avoid destructive changes to existing data.

## Setup

Run `SETUP_FIRST_TIME.bat` for the first install, then use `RUN_WOODFLOW.bat` to start the website. The startup script applies migrations and idempotently ensures the first-install owner account and administrative-area data are present. The owner can create the second administrator from the website.


## Latest interface refinements

- The public site's initial HTML language and text direction now follow the saved language cookie, avoiding an English left-to-right first render for Arabic visitors. Language switching updates text nodes without destroying nested icons or notification badges.
- The homepage hero gallery now uses a full-width layout when only one approved inspiration image is available, and image titles are selected in the visitor's language.
- Product details and product options remain separate pages. Guest purchase buttons carry the customer to sign-in or registration and then back to the intended options flow.
- About WoodFlow and How to Order now start with expanded bilingual copy; existing non-default content is preserved by the copy migration, and owners can edit both languages from Website Administration.
- The unused legacy factory-dashboard template has been removed. Inventory database tables are retained only for backward compatibility and data preservation; no warehouse management route, form, or page is exposed.


## Customer conversation, product validation, and language refinement

- Customers can now reply directly in the private order conversation. Replies are saved against the same order and notify both full administrators and order-operations employees. Customer messages are marked read when the factory opens the order thread.
- A basket line now requires every option the factory actually offers (colour/material where configured, and exactly one of a factory size or a complete custom length/width pair). Checkout and attaching to a pending order re-check the session data, so old or malformed basket sessions cannot bypass the options step.
- A product may appear only once in a basket. Attaching a basket to an existing pending order is also blocked when that same product is already part of the order. Customers can still buy the same product again in a separate new order.
- Custom measurements are stored in the dedicated length and width fields and shown once, separately from factory-size labels.
- The homepage category gallery is hidden for signed-in customers while the product catalogue remains available.
- In-site administration copy is translated according to the selected language. The extra “current language” header pill is removed. Every administration subpage has a back link or a role-aware fallback back link.
- These changes do not add database fields or require a new migration.


## Final conversation and storefront polish

The signed-in homepage now hides category labels on the hero gallery cards as well as the guest-only category strip. The legacy basket-add endpoint routes customers back to the separate product-options page whenever a submitted option is missing or invalid. Language switching updates both the document and body direction without adding a separate current-language badge.


## Latest revision: delivery, initial owner and landing page

- Replaced homepage catalogue imagery/cards with a CSS-drawn furniture showroom scene. The live product catalogue remains on the Furniture page only.
- Added the 10-day estimated delivery window and mandatory exact date at factory confirmation.
- Added owner-only delivery coverage management for all 27 governorates and 230 curated customer-facing delivery areas; unsupported areas remain visible but cannot be ordered. Delivery fees remain blank unless the owner enters them.
- Added a bilingual/partial-keyword chatbot match for area names and FAQ keywords.
- Removed the four supplementary design-discovery prompts added in migration 0018, preserving the original seven editable questions.
- Added a first-install bootstrap owner account `woodflow` / `woodflow`; existing credentials are never reset. Change the default password immediately.
- Added account self-service username/name/password changes without changing permissions.

## Delivery areas and delivery date

- The provided centers PDF is the baseline reference for 185 centers across 22 governorates; it explicitly does not include center divisions for Cairo, Port Said, Suez, South Sinai and Red Sea. WoodFlow supplements it with a smaller curated set of common urban delivery zones so all 27 governorates have usable customer-friendly selections; the raw 365-row export is not exposed in checkout.
- The owner enables or disables coverage per area in the in-site Delivery Areas screen. All areas remain visible to customers; an uncovered area cannot be used to submit an order. Delivery fees remain blank until entered by the owner.
- Customers see an expected delivery window of 10 days when they submit an order. Confirming the order requires the factory to set an exact date, which is shown to the customer and sent as an account notification.
- The homepage hero is a CSS illustration of furniture and no longer displays live catalogue products.


## Finished stock and final delivery-area refinement (2026-11-28)

- Each product stores an available finished-goods quantity. Product create/edit requires a count; product lists and customer catalogue cards show the current status.
- Pending and confirmed order items reserve stock transactionally. Oversell attempts raise a validation error; reducing/removing an unfulfilled line or cancelling an unfulfilled order releases the reservation once.
- ProductStockMovement records opening count, manual adjustment, order reservation and release. A zero-stock transition sends an in-site notification to both owner accounts and Order Operations / Product Catalogue staff.
- The checkout area list was curated to 230 clean labels across 27 governorates (185 centres based on the user PDF plus 45 urban delivery zones). Customer labels omit “قسم” and “مركز”. The importer runs offline, preserves area fees / coverage and owner-disabled rows, and hides obsolete imported rows without breaking historical order references.
- Delivery-area management supports select-all and bulk removal; removals are soft deactivations so historical addresses and orders remain intact.
- Global back navigation is added when a page does not provide its own back link. Homepage hero Arabic / English copy remains editable from the owner website-content page.

## 29 November 2026 — Visual and administration refinement

- Added a locally stored, photorealistic interior hero image (`static/images/woodflow-hero-interior.webp`) and replaced the previous vector showroom artwork. The hero uses a fixed-background treatment, scroll-responsive blur, and reduced-motion-aware section reveals.
- Reworked the public footer into spaced brand, navigation, and contact/social columns to prevent bilingual text and links from running together.
- Added explicit high-contrast account-trigger states and readable hover/focus states for the Website Settings navigation item.
- Rebuilt delivery coverage editing as a bulk form: current delivery regions are enabled by default, fees remain blank, and visible rows can be saved together. Unsupported areas can be marked individually; bulk removal remains separate and preserves historical order/address references.
- Updated both region import commands and added migration `0025_style_options_and_delivery_defaults` so existing active delivery areas default to covered and new customer-facing district rows are enabled by default.
- Added one field-level save button under each website-content input plus a final Save All action. Individual saves validate and update only the selected model field.
- Removed the duplicate legacy `wood_type` input from product administration. Factory style choices now use the same chip editor as colours, materials, and sizes; customers can select a factory-defined style and the selection is stored on the order item.
- Kept account creation limited to Customer, Employee, and Admin roles; the two-admin limit and employee workspace restrictions remain in place.
- Asset cache versions were bumped for the refreshed header and CSS.

### Checks

- Python files compile successfully with `compileall`.
- JavaScript files pass `node --check`.
- Modified templates pass the static HTML tag-balance check.
- CSS files pass brace-balance checks.
- Django runtime checks and the test suite were not run: Django is not installed in this isolated build environment, and package installation could not reach the package index. Run `python manage.py check` and `python manage.py test store` after installing `requirements.txt` locally.

### Database update

Run `python manage.py migrate` after backing up the database. Migration `0025_style_options_and_delivery_defaults` adds the selected style to order items, expands the product style-options field, and sets active customer-facing delivery areas to covered by default. Delivery fees are not populated by the migration.
