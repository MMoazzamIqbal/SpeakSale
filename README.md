# SpeakSale

Speak a sale and it becomes a priced record in PostgreSQL. Built for my stationery shop.

Python + Gemini + PostgreSQL pipeline with a review queue for orders the system can't match confidently.

## How it works

1. **Record**: press a key and speak the orders. The audio is saved and registered in the `recordings` table.
2. **Extract**: Gemini turns the audio into structured customers and items.
3. **Match**: Python shortlists catalog candidates for each item, then Gemini picks the exact product and fills its attributes (color, tip, etc.).
4. **Price**: prices come from the catalog or from what was spoken. If a total paid was spoken, the discount is spread across items by profit share.
5. **Save**: the sale and its items are stored in one database transaction.
6. **Review**: customers that can't be matched, or that hit an error, go to a `pending_customers` queue and are fixed by hand.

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
4. Add products to the catalog. A sample is in `sample_data/products_sample.csv`.

## Usage

1. Open `main.ipynb` and run the first cell. It starts the recorder and the worker.
2. Press `x` to start recording. Press `x` once to stop and save, or twice quickly to stop and process immediately. Press `0` to shut down.
3. To process recordings that are waiting, run `process_waiting()`.
4. To fix customers in the review queue:
   ```python
   from pendings import show_pending, resolve_pending_customer

   show_pending()                                    # shows the oldest pending customer with numbered fields
   resolve_pending_customer(update_values=[(6, "DOL-BRD")])   # (field number, new value)
   ```

## Status

Working end to end. Planned next: Streamlit app, receipt printing, hands-free recording trigger.

## License

MIT
