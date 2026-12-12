# Market and Sales Management: Week 1 design pack

**Owner:** Njoya Medin-Praise Alambi (Architecture, Accounts and Marketplace Lead)
**Status:** v0.1, draft for agreement with Gunzs (Inventory), Lum (Finance and platform) and Vincent (traceability)
**App:** `apps/marketplace` · **Branch:** `feature/marketplace-design`

This pack contains what the Week 1 plan asks of the Marketplace lead: requirement IDs, use cases, the order state diagram, the service contracts with Inventory and Finance, and the external-service choice (see [`EXTERNAL_SERVICE_FEASIBILITY.md`](EXTERNAL_SERVICE_FEASIBILITY.md)). Code starts on `feature/marketplace` once the contracts in sections 5 and 6 are agreed.

**Decisions needed from the team** are collected in [section 8](#8-decisions-needed).

---

## 1. Scope

**In scope:** produce listings created from a farmer's inventory; public browsing and search; buyer orders and order items; the order lifecycle from placement to completion, rejection or cancellation; stock reservation, release and fulfilment through Inventory; the hand-off to Finance for invoices and payments; e-mail notifications through an external provider; a farmer sales dashboard; PDF order receipts and a sales report; a versioned API; tests.

**Out of scope:** online payment collection (payments are made outside SAMS and recorded manually in Finance); delivery logistics; ratings and reviews; buyer-to-farmer chat.

## 2. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-MKT-01 | A farmer shall create, edit and save a produce listing from one of their own **produce** inventory items, with title, description, unit price (FCFA), minimum order quantity, pickup town and delivery option. | Must |
| FR-MKT-02 | A farmer shall publish, pause, resume and archive their listings. Only PUBLISHED listings are visible to visitors and buyers. An item can have at most one listing that is not archived. | Must |
| FR-MKT-03 | Any visitor shall browse published listings without signing in, and search or filter them by produce name, town and price range, with paged results. | Must |
| FR-MKT-04 | A listing page shall show the price, unit, available quantity (from Inventory), pickup town and the farmer's public display name. Farm locations and private data are never shown. | Must |
| FR-MKT-05 | Only a signed-in user with the BUYER role shall place an order. A visitor who tries is sent to sign in or register. | Must |
| FR-MKT-06 | An order shall be placed with exactly one farmer. A buyer's basket with produce from several farmers is split into one order per farmer. | Must |
| FR-MKT-07 | Order placement shall validate each line: quantity above zero, at least the listing's minimum, listing still PUBLISHED; and a delivery address when delivery is chosen. The unit price is copied into the order line. | Must |
| FR-MKT-08 | Order placement shall reserve stock for every line through Inventory in the same database transaction. If any line cannot be reserved, nothing is saved and the buyer sees the quantity still available. | Must |
| FR-MKT-09 | A farmer shall see the orders they received and confirm, reject (with reason), mark ready, complete, or cancel (with reason) them, following the state machine in section 4. | Must |
| FR-MKT-10 | A buyer shall see their own orders with current status and cancel an order while it is PENDING. | Must |
| FR-MKT-11 | Rejecting or cancelling an order shall release its reservations; completing an order shall fulfil them (stock-out) through Inventory. | Must |
| FR-MKT-12 | Confirming an order shall ask Finance to issue the invoice for the order total. A farmer cannot cancel an order whose invoice has a recorded payment. | Must |
| FR-MKT-13 | SAMS shall send e-mail notifications through an external provider when an order is placed, confirmed, rejected, cancelled, ready or completed, and when a payment is recorded. Each attempt, its result and the provider's message ID are stored. A failed e-mail never undoes an order change and can be retried. | Must |
| FR-MKT-14 | Every order status change shall be recorded with the old and new status, who made it, when, and any reason. | Should |
| FR-MKT-15 | A farmer sales dashboard shall show orders by status, sales total for a chosen period, top-selling produce and listings with low availability. | Must |
| FR-MKT-16 | SAMS shall produce a PDF order receipt for the buyer and farmer, and a PDF sales report for a farmer and period. | Must |
| FR-MKT-17 | Listings and orders shall be available through the versioned REST API (`/api/v1/marketplace/…`) following the platform's API and error conventions, and documented in OpenAPI. | Must |
| FR-MKT-18 | Every Marketplace query shall be limited to records the user may see: farmers their own listings and received orders, buyers their own orders, and all of them within their site once site separation is in place. | Must |

### Non-functional requirements

| ID | Requirement | Measure |
|---|---|---|
| NFR-MKT-01 | No overselling under concurrent orders | Automated test: two simultaneous orders for the last units; exactly one succeeds. |
| NFR-MKT-02 | Responsive listing search | 95% of search requests under 1 s with 1,000 published listings on the deployed environment. |
| NFR-MKT-03 | Access control is enforced on the server | Every view and API endpoint has a test that a wrong role or another farmer's user gets 403/404. |
| NFR-MKT-04 | E-mail failures are isolated | Test: provider error leaves the order change saved and the notification marked FAILED. |
| NFR-MKT-05 | Secrets stay out of source control | Provider API key read only from environment variables; repository scan finds no key. |
| NFR-MKT-06 | Test coverage | At least 70% line coverage of `apps/marketplace` business logic (services, models). |

## 3. Data model

Builds on the merged `apps.accounts` models and the Inventory models in PR #5 (`InventoryItem`, `StockReservation`). Table names follow the team convention (plural snake_case, `<entity>_id` keys).

| Table | Key columns | Notes |
|---|---|---|
| `produce_listings` | `listing_id`, `farmer_id` → `farmer_profiles`, `item_id` → `inventory_items`, `title`, `description`, `unit_price` NUMERIC(12,2), `currency` (`XAF`), `minimum_order_quantity`, `pickup_town`, `delivery_option`, `status`, `published_at` | The unit comes from the inventory item. The item must be in the PRODUCE category and belong to the same farmer. At most one non-archived listing per item. |
| `orders` | `order_id`, `order_number` (unique, `ORD-2026-000123`), `buyer_id` → `buyer_profiles`, `farmer_id` → `farmer_profiles`, `status`, `fulfilment_method`, `delivery_address`, `subtotal`, `delivery_fee`, `total_amount`, `currency`, `placed_at`, `confirmed_at`, `completed_at`, `cancelled_at`, `cancellation_reason` | `total_amount = subtotal + delivery_fee` (database check). |
| `order_items` | `order_item_id`, `order_id`, `listing_id`, `quantity`, `unit_price`, `line_total` | Unique (`order_id`, `listing_id`); `line_total = quantity × unit_price`. |
| `order_status_events` | `event_id`, `order_id`, `from_status`, `to_status`, `changed_by` → `users`, `reason`, `created_at` | FR-MKT-14; feeds the audit log. |
| `email_notifications` | `notification_id`, `order_id` (nullable), `event`, `recipient`, `subject`, `status` (QUEUED / SENT / FAILED), `provider`, `provider_message_id`, `error`, `attempts`, `sandbox`, `created_at`, `sent_at` | FR-MKT-13. Stores the provider's response, never the API key. |

A `site_id` column is expected on listings and orders once Lum's site model is merged (decision D-1).

## 4. Order lifecycle

![Order state machine](diagrams/SAMS_Marketplace_OrderStateMachine_v0.1.png)

Editable source: [`diagrams/editable_source/SAMS_Marketplace_OrderStateMachine_v0.1.drawio`](diagrams/editable_source/SAMS_Marketplace_OrderStateMachine_v0.1.drawio) (open at app.diagrams.net).

| From | Event (who) | Guard | To | Actions |
|---|---|---|---|---|
| (start) | place order (buyer) | stock available for every line | PENDING | reserve stock; e-mail buyer and farmer |
| PENDING | confirm (farmer) | | CONFIRMED | Finance issues invoice; e-mail buyer |
| PENDING | reject (farmer, reason) | | REJECTED | release stock; e-mail buyer |
| PENDING | cancel (buyer) | | CANCELLED | release stock; e-mail farmer |
| CONFIRMED | mark ready (farmer) | | READY | e-mail buyer |
| CONFIRMED, READY | cancel (farmer, reason) | no payment recorded | CANCELLED | release stock; Finance cancels invoice; e-mail buyer |
| READY | complete hand-over (farmer) | | COMPLETED | fulfil reservation (stock-out); e-mail buyer |

REJECTED, CANCELLED and COMPLETED are final. Any other transition is refused with a clear error. Each change writes an `order_status_events` row.

**Listing lifecycle:** DRAFT → PUBLISHED ⇄ PAUSED; PUBLISHED → SOLD_OUT automatically when available quantity reaches zero (back to PUBLISHED when stock is added); any → ARCHIVED (final).

## 5. Contract with Inventory (Gunzs)

Marketplace uses only the public service functions in `apps/inventory/services.py` (PR #5); it never writes inventory tables directly.

| Marketplace step | Inventory call | Expected behaviour |
|---|---|---|
| Show availability | `item.available_stock` | Total stock minus active reservations. |
| Place order (each line) | `reserve_stock(item=…, quantity=…, order_reference=order.order_number)` | Locks the item row; raises `ValidationError` if not enough is available. |
| Reject / cancel | `release_reservation(order_reference=order.order_number)` | Releases all ACTIVE reservations of the order; returns the count (0 is not an error). |
| Complete | `fulfil_reservation(order_reference=order.order_number, performed_by=farmer_user)` | Deducts stock (FEFO), writes OUT movements, marks reservations FULFILLED. |

**Agreements proposed to Gunzs:**
1. `order_reference` is the order number string (`ORD-YYYY-NNNNNN`), one reference for all lines of an order.
2. Marketplace calls `reserve_stock` for an order's lines **in ascending `item_id` order**, inside one outer transaction, so two orders with overlapping items always lock rows in the same order (no deadlocks).
3. A `ValidationError` from `reserve_stock` rolls back the whole order. Marketplace shows the message to the buyer.
4. Marketplace checks that the item is a PRODUCE item owned by the listing's farmer; Inventory may add the same check as a safeguard.
5. A cross-module test (owned jointly, verified by Vincent) places two concurrent orders for the last units and checks that only one succeeds (NFR-MKT-01).

## 6. Contract with Finance (Lum)

Finance owns invoices, payments, receipts and the ledger. Marketplace only triggers and reads.

| Marketplace step | Finance call (proposed) | Expected behaviour |
|---|---|---|
| Confirm order | `issue_invoice_for_order(order)` | Creates the order's single invoice for `order.total_amount`; calling it twice returns the same invoice. |
| Farmer cancels a confirmed or ready order | `cancel_invoice_for_order(order)` | Cancels the invoice; raises `ValidationError` if a non-voided payment exists, and the cancellation is then refused. |
| Show payment status | `invoice_status_for_order(order)` | Returns UNPAID / PARTIALLY_PAID / PAID / CANCELLED, or None before confirmation. |
| Payment recorded (in Finance) | Finance calls `apps.marketplace.notifications.notify_payment_recorded(order, amount, method, reference)` | Marketplace e-mails the buyer a payment receipt. |

Marketplace never marks an order as paid and never stores payment amounts, so there is one source of truth for money and no duplicate or unverified payment claims. Until Finance's functions exist, Marketplace calls them through a small adapter that tests can replace.

## 7. Use cases

| ID | Use case | Actor | Requirements |
|---|---|---|---|
| UC-MKT-01 | Browse and search listings | Public Visitor, Buyer | FR-MKT-03, 04 |
| UC-MKT-02 | Publish and manage listings | Farmer | FR-MKT-01, 02 |
| UC-MKT-03 | Place an order | Buyer | FR-MKT-05 to 08, 13 |
| UC-MKT-04 | Process an order | Farmer | FR-MKT-09, 11, 12, 13, 14 |
| UC-MKT-05 | Track or cancel own order | Buyer | FR-MKT-10, 11 |
| UC-MKT-06 | View sales dashboard and reports | Farmer | FR-MKT-15, 16 |

### UC-MKT-01 Browse and search listings
- **Actor:** Public Visitor or Buyer. **Precondition:** none.
- **Main flow:** 1. The user opens the marketplace. 2. SAMS lists published listings with photo, title, price per unit, available quantity, farmer display name and pickup town. 3. The user searches or filters by produce, town or price. 4. The user opens a listing to see its details.
- **Alternatives:** 2a. No listings match: SAMS says so and offers to clear filters. 4a. The listing is sold out: it shows as unavailable and cannot be ordered.
- **Postcondition:** none (read only).

### UC-MKT-03 Place an order
- **Actor:** Buyer. **Preconditions:** signed in as a buyer; the listing is published.
- **Main flow:** 1. The buyer chooses Order on a listing and enters the quantity. 2. The buyer chooses pickup or delivery and, for delivery, the address. 3. The buyer submits. 4. SAMS validates the lines (FR-MKT-07). 5. In one transaction, SAMS creates the order (PENDING) and its lines, then reserves stock for each line through Inventory. 6. SAMS commits and shows the order number. 7. After commit, SAMS e-mails the buyer and the farmer.
- **Alternatives:** 1a. Not signed in: SAMS asks the visitor to sign in or register, then returns. 1b. Lines from several farmers: one order per farmer, each through steps 4–7.
- **Exceptions:** 4a. Invalid data: errors shown, nothing saved. 5a. Not enough stock: the transaction is rolled back, nothing is saved, and the buyer sees the quantity still available. 7a. The e-mail fails: the order stays placed; the notification is marked FAILED for retry.
- **Postcondition:** a PENDING order with ACTIVE reservations exists, and the farmer sees it.

### UC-MKT-04 Process an order
- **Actor:** Farmer. **Preconditions:** signed in as a farmer; the order belongs to the farmer.
- **Main flow:** 1. The farmer opens Incoming orders and selects a PENDING order. 2. The farmer confirms it, entering a delivery fee if needed; SAMS sets CONFIRMED, asks Finance to issue the invoice and e-mails the buyer. 3. The farmer marks the order READY; SAMS e-mails the buyer. 4. At hand-over the farmer marks it COMPLETED; SAMS fulfils the reservations through Inventory and e-mails the buyer.
- **Alternatives:** 2a. The farmer rejects the order with a reason: REJECTED, stock released, buyer e-mailed. 3a/4a. The farmer cancels with a reason: CANCELLED, stock released, invoice cancelled, buyer e-mailed.
- **Exceptions:** 3a.1 A payment is already recorded: the cancellation is refused until the payment is voided in Finance. Any action not allowed from the current status is refused.
- **Postcondition:** the order is in the new status and a status event is recorded.

## 8. Decisions needed

| # | Decision | With | Proposal |
|---|---|---|---|
| D-1 | How listings and orders relate to sites/tenants, and whether buyers see listings from every site | Lum | Listings and orders carry `site_id` from the farmer's site; the public marketplace shows all sites unless the lecturer's multi-site interpretation says otherwise. |
| D-2 | API framework and conventions (Django REST Framework? error format?) | Lum | Follow whatever Lum fixes for `/api/v1/`; Marketplace adds its endpoints under `/api/v1/marketplace/`. |
| D-3 | `order_reference` format and lock order (section 5) | Gunzs | As proposed. |
| D-4 | Finance function names and behaviour (section 6) | Lum | As proposed. |
| D-5 | E-mail provider and the environment variables for its key | Lum | Brevo; `EMAIL_PROVIDER`, `BREVO_API_KEY`, `EMAIL_FROM` (see the feasibility note). |
| D-6 | Currency | All | XAF (FCFA), whole francs shown; stored as NUMERIC(12,2). |

## 9. Traceability (for Vincent's register)

| Requirement | Design | Planned test |
|---|---|---|
| FR-MKT-01, 02 | `produce_listings`; listing lifecycle | listing create/publish/archive; wrong-farmer item refused |
| FR-MKT-03, 04 | public listing views/API | search filters; private fields absent |
| FR-MKT-05 to 08 | `orders`, `order_items`; Inventory `reserve_stock` | visitor refused; validation; rollback on insufficient stock; concurrency (NFR-MKT-01) |
| FR-MKT-09 to 11 | state machine (section 4); Inventory release/fulfil | every allowed and refused transition |
| FR-MKT-12 | Finance contract (section 6) | invoice on confirm; cancel refused after payment |
| FR-MKT-13 | `email_notifications`; provider adapter | e-mail sent after commit; failure isolated; retry |
| FR-MKT-14 | `order_status_events` | one event per change |
| FR-MKT-15, 16 | dashboard and PDF views | totals match orders; PDF generated |
| FR-MKT-17 | `/api/v1/marketplace/` | API tests; OpenAPI schema |
| FR-MKT-18 | ownership and site scoping | cross-farmer and cross-site negative tests |
