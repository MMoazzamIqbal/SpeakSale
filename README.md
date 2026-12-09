# SpeakSale

Speak a sale and it becomes a priced record in PostgreSQL. Built for my stationery shop.

**Stack:** Python, Gemini, PostgreSQL, pandas.

## The problem

Most products in my shop have no barcode, and we can't afford a person just for the till. Typing every item by hand is slow, and customers are waiting. While packing an order, my hands are busy but I can still talk.

So the idea is simple: say the order out loud while preparing it, and let the system write the sale into the database.

## Example

> "Customer is a wholesaler. Two dollar board markers, one piano xtreme pen, total 1000. Order end."

<!-- Replace this block with a real test: the sentence you said, and the rows it produced in sale_items. -->

| product | quantity | unit_price | price_source |
|---|---|---|---|
| ... | ... | ... | ... |

## How it works

1. **Record.** Press a key and speak. The audio is saved and registered in the `recordings` table.
2. **Extract.** Gemini turns the audio into structured customers and items: product words, quantity, unit, any spoken price, and any total paid. The result is stored, so a retry never pays for the AI call twice.
3. **Match.** Python shortlists catalog candidates for each item by fuzzy keyword matching. Then Gemini chooses the exact product from that shortlist only, and fills in its attributes (color, tip, and so on) using values that exist in the catalog.
4. **Price.** The price is the one spoken, or the catalog price (wholesale for wholesalers). Everything is converted to pieces. If a total paid was spoken, the discount is spread across the items by profit share.
5. **Save.** The sale and all its items are written in one database transaction.
6. **Review.** A customer that can't be matched with confidence, or that hits an error, goes to the `pending_customers` queue instead of the sales table. I fix it by hand and it is then saved as a normal sale.

If the internet is down, the recording stays in the database as "received" and is processed later.

## Design decisions

- **Never guess.** A wrong sale in the books is worse than a slow one, so anything uncertain goes to the review queue.
- **The AI only chooses from candidates.** It cannot invent a product or an attribute that isn't in the catalog.
- **Save every step.** The raw recording, the extracted JSON, and every error are stored, so a failed recording can be resumed without starting over.

## Project structure

| File | Purpose |
|---|---|
| `recorder.py` | Keyboard-controlled audio recorder |
| `ai_pipeline.py` | Gemini calls (audio extraction, product disambiguation) |
| `pipeline.py` | Main processing flow for one recording |
| `helper_functions.py` | Candidate matching, pricing and discounts, error helpers |
| `db.py` | Database access (recordings, sales, pending customers, catalog) |
| `pendings.py` | `show_pending()` and `resolve_pending_customer()` for the review queue |
| `config.py` | Settings read from environment variables |
| `main.ipynb` | Starts the recorder and the processing worker |
| `sql/` | Database schema |
| `sample_data/` | Sample product catalog |

## Setup

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and set `MY_API_KEY` (Gemini) and `SHOP_DB_URL` (PostgreSQL connection URL).
3. Create the tables by running the files in `sql/` against your database.
4. Add products to the catalog. A sample is in `sample_data/`.

## Usage

1. Open `main.ipynb` and run the first cell. It starts the recorder and the worker.
2. Press the record key (default `x`) to start recording. Press it once to stop and save, or twice quickly to stop and process immediately. Press the shutdown key (default `0`) to shut down.

   The keys and recorder settings can be changed in your `.env` file, so use whatever suits you:

   | Setting | Default | Meaning |
   |---|---|---|
   | `RECORD_TOGGLE_KEY` | `x` | Starts and stops recording. Use a single character, or a key name such as `f9` or `space`. |
   | `SHUTDOWN_KEY` | `0` | Stops the recorder and the worker. Must be different from the record key. |
   | `DOUBLE_PRESS_WINDOW_SECONDS` | `1` | How quickly the second press must come to count as "process now". |
   | `RECORDINGS_DIR` | see `config.py` | Folder where audio files are saved. Set this to a folder on your own computer. |
3. To process recordings that are waiting, run `process_waiting()`.
4. To fix customers in the review queue:

```python
from pendings import show_pending, resolve_pending_customer

show_pending()                                   # shows the oldest pending customer, with numbered fields
resolve_pending_customer(update_values=[(6, "your-product-id")])   # (field number, new value)
```

## Status and limitations

- Working end to end on test recordings. No real sales have been recorded yet.
- Needs an internet connection for Gemini.
- Receipt and invoice printing is not built yet.
- Planned next: Streamlit app, receipt printing, hands-free recording trigger.

## License

MIT