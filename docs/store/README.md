# Store pictures

Ten pictures for the project README and store listing. Each is a 3840x2160 PNG.

| File | Caption |
| --- | --- |
| [1-cover.png](1-cover.png) | **From quote to paid invoice.** QuoteX keeps your quotes, orders, delivery notes and invoices together in one app on your Windows PC. |
| [2-quotes.png](2-quotes.png) | **Build quotes that add themselves up.** Pick products, set price and quantity, and the subtotal, tax and grand total follow as you type. |
| [3-documents.png](3-documents.png) | **Type it once, print four documents.** Turn a quote into a sales order, a delivery note and an invoice. The items carry over every time. |
| [4-templates.png](4-templates.png) | **Decide what gets printed.** Hide a column, rename it, move it, or add your own text. The preview follows each change. |
| [5-follow-ups.png](5-follow-ups.png) | **Remember who to call back.** Add a to-do to any customer, give it a due date, and tick it off when it is done. |
| [6-invoices.png](6-invoices.png) | **See who still owes you.** Every invoice is marked paid or unpaid. Filter by customer, status or date to find the ones to chase. |
| [7-profit.png](7-profit.png) | **You see the profit, they see the price.** Cost, profit and margin on every quote. The printout shows only what they pay. |
| [8-your-pc.png](8-your-pc.png) | **Your records stay on your PC.** QuoteX runs from one folder. Your database sits beside the app, so a backup is a copy of your files. |
| [9-import.png](9-import.png) | **Let AI read the price list.** Upload a supplier's PDF or photo and the products come back as rows. You check them before anything is imported. |
| [10-agent.png](10-agent.png) | **Ask for a quote, then approve it.** The chat agent finds the customer and the product. In ask mode, no quote is saved until you approve it. In development. |

The screenshots are real captures of the app. The companies, people, prices and totals in them are made up.
The AI results in 9 and 10 are unedited output from LFM3-Omni-2B, a small model running on the same PC. Other models can give different results.
Picture 10 shows the chat agent, which is still in development and not part of the `main` branch.

## Editing

`source/` holds one HTML file per picture, the shared `slides.css`, the app captures in `shots/`, and the fonts
(Schibsted Grotesk and Public Sans, both under the SIL Open Font License).

Change the text or layout in the HTML, then export again from `source/`:

```powershell
npm install --no-save playwright-core
node export.mjs            # all ten
node export.mjs 1-cover    # only one
```

The export uses the installed Microsoft Edge. Set `BROWSER_CHANNEL=chrome` to use Chrome.
