# Egypt delivery-area list

WoodFlow now ships with an **offline curated checkout list** at `store/data/egypt_admin/woodflow_delivery_areas.json`. It contains 27 governorates and 230 customer-friendly delivery-area names. The list is intentionally shorter and more readable than a raw administrative export: customer-facing labels omit prefixes such as “قسم” and “مركز”, and repeated or confusing section-level records are not exposed.

The 185 centre names are based on the user-provided `قائمة مراكز مصر` PDF. Its introduction states that the 185 centres span 22 governorates, and identifies Cairo, Port Said, Suez, South Sinai and Red Sea as the five governorates not divided into centres in that reference. A small set of common urban zones supplements the list so customers in those urban governorates and major cities can still select a useful delivery area.

The upstream [Egypt administrative divisions dataset](https://github.com/open-admin-data/egypt-administrative-divisions) was consulted for cross-checking common area names and governorate spelling. Its raw 365-row district export is **not** imported or exposed as WoodFlow's customer-facing list. That upstream dataset is published under Creative Commons Attribution 4.0 International (CC BY 4.0).

Run `python manage.py import_woodflow_delivery_areas` after migrations. This reads the bundled JSON and does not require an internet connection. Existing customer-entered coverage flags and fees are preserved when matching known areas. New rows start with delivery disabled and an empty fee. Owner-removed areas are kept inactive on future setup runs, and historical orders / saved addresses retain their original foreign-key references.
