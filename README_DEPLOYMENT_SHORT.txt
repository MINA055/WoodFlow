WOODFLOW ONLINE DEMO

1) Upload this project folder to a PRIVATE GitHub repository.
2) Create a PostgreSQL project at https://neon.com and copy its direct connection string.
3) Create a PRIVATE Cloudflare R2 bucket and bucket-scoped Object Read & Write API token.
4) At https://render.com choose New > Blueprint and connect the GitHub repository.
5) Provide DATABASE_URL and the four R2 values requested by render.yaml.
6) Set WOODFLOW_OWNER_PASSWORD to a strong password; the owner account is bootstrapped during the build.
7) Visit the public .onrender.com URL.

Read DEPLOYMENT_GUIDE_AR.md for detailed Arabic instructions.

IMPORTANT:
- Do not upload .env, db.sqlite3, media/, or credentials to GitHub.
- Neon stores shared database records: products, accounts, orders, FAQs, delivery areas and editable site content.
- Cloudflare R2 stores uploaded media persistently. Keep the same bucket and credentials between deployments.
- Render free web services have an ephemeral local filesystem; hosted startup refuses to run without R2 configuration.
- Render free services may sleep after inactivity. Visa is not a real payment gateway.
- This is a demo site, not a production factory system.
