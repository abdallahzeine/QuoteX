# QuoteX

Quotes, sales orders, delivery notes and invoices in one app that runs on your own Windows PC.

![From quote to paid invoice. The QuoteX dashboard with quote, product, customer and revenue totals.](docs/store/1-cover.png)

## What you can do

| | |
| --- | --- |
| ![Build quotes that add themselves up. The quote editor with line totals, tax and grand total.](docs/store/2-quotes.png) | ![Type it once, print four documents. A printed quote, sales order, delivery note and invoice.](docs/store/3-documents.png) |
| ![Decide what gets printed. The print template editor beside its preview.](docs/store/4-templates.png) | ![Remember who to call back. Follow-up actions with due dates on a customer.](docs/store/5-follow-ups.png) |
| ![See who still owes you. The invoice list with paid and unpaid labels.](docs/store/6-invoices.png) | ![You see the profit, they see the price. The profit summary beside the printed quote.](docs/store/7-profit.png) |

- **Quotes:** add products, prices, quantities and a tax profile. See cost, profit and margin per line and per quote.
- **Documents:** turn a quote into a sales order, delivery note or invoice, each with its own number. Record who received a delivery and how an invoice was paid.
- **Printing:** print any of the four documents, or save it as a PDF from the browser's print window. Change columns, sections, labels and text blocks per document type.
- **Customers:** see every document, the outstanding balance and the follow-up list on one page.
- **Products:** keep cost and selling prices. You can also import products from PDFs and photos with an AI model. This needs your own API key, and the files you import are sent to the provider you choose.
- **Companies and taxes:** sell under more than one company, each with its own logo and terms, and keep several tax rates.

## AI features

| | |
| --- | --- |
| ![Let AI read the price list. A supplier price list beside the product rows read from it.](docs/store/9-import.png) | ![Ask the agent, get the quote. A chat in QuoteX and the new quote at the top of the quote list.](docs/store/10-agent.png) |

- **Product import:** upload a PDF or photo, check the rows the model found, fill in your cost and selling prices, then import.
- **Chat agent:** ask about quotes, customers and products, or have it create a quote for you. Set it to ask mode and it waits for your approval before each change to them.

## Your data

![Your records stay on your PC. Open QuoteX.exe, work in your browser, copy three items to back up.](docs/store/8-your-pc.png)

QuoteX runs a small server on your PC and opens in your browser. It stores its records in `db.sqlite3` next to the app. To back up, close QuoteX and copy `db.sqlite3`, `media` and `.env`.

The dashboard charts load their drawing library from the internet, so they need a connection.

## Run from source

You need Windows, Python 3.12 and Node.js.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r req.txt
python manage.py migrate
python manage.py createsuperuser

cd frontend
npm install
cd ..

.\run.ps1
```

`run.ps1` opens two terminals, one for the Django server and one for the Vite dev server. Then open <http://127.0.0.1:5173> and sign in.

## Build QuoteX.exe

```powershell
pip install pyinstaller
.\build_exe.ps1
```

The app is written to `dist\QuoteX\`. See [docs/packaging.md](docs/packaging.md) for first run, updates and moving data from QuoteX 0.2.

## Built with

Django, Django REST Framework, SQLite, React, TypeScript, Vite, Tailwind CSS and daisyUI.

The pictures, their captions and their source are in [docs/store](docs/store/README.md).
