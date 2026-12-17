# Definitions to review

The four business choices are approved by the project owner. The other definitions are drafts sent for review. Every figure below was measured on the Olist data.

## Choices approved by the project owner

1. **Repeat customer rate** (2026-12-16): Customers who ordered on two or more different days in the period, divided by customers who ordered at least once. Several orders on one day are a single visit. Counts orders of every status.
2. **Revenue (sales)** (2026-12-16): Sum of price in order_items for orders with status delivered. Leaves out freight.
3. **Cancellation rate** (2026-12-16): Orders with status canceled (spelt with one l in the data) divided by all orders. Unavailable orders are reported separately.
4. **Late delivery rate** (2026-12-16): Among delivered orders with a delivery date, the share delivered on a calendar day after the estimated day. Compare dates, not times, because the estimate is stored as midnight.

## All definitions

### Customer

One person, identified by customer_unique_id. Never count customer_id, which is new for every order.

- Number of customers: **96,096**
- Counting customer_id: 99,441

### Repeat customer rate

Customers who ordered on two or more different days in the period, divided by customers who ordered at least once. Several orders on one day are a single visit. Counts orders of every status.

- Repeat customer rate in 2017 (%): **1.71**
- Grouping by customer_id: 0

### Number of orders

All orders placed, whatever their status, unless the question says delivered, cancelled and so on. Count from orders, not order_items, because some orders have no items listed.

- Number of orders: **99,441**
- Counting item rows as orders: 112,650

### Revenue (sales)

Sum of price in order_items for orders with status delivered. Leaves out freight.

- Revenue, all time (R$): **13,221,498**
- Adding up all payments, which include freight and undelivered orders: 16,008,872

### Average order value

Revenue divided by the number of delivered orders. Not the average item price.

- Average order value (R$): **137.04**
- Averaging the item prices: 120.65

### Amount paid

Sum of payment_value. An order can have several payments and several items, so total the payments per order before joining order_items.

- Total amount paid (R$): **16,008,872**
- Joining payments directly to items: 20,308,135

### Units sold

Number of rows in order_items. order_item_id is a position within the order, not a quantity.

- Units in all orders: **112,650**
- Adding up order_item_id: 134,936

### Cancellation rate

Orders with status canceled (spelt with one l in the data) divided by all orders. Unavailable orders are reported separately.

- Cancellation rate (%): **0.63**
- Using the British spelling, which matches nothing: 0

### Late delivery rate

Among delivered orders with a delivery date, the share delivered on a calendar day after the estimated day. Compare dates, not times, because the estimate is stored as midnight.

- Late delivery rate (%): **6.77**
- Comparing with midnight, so same-day arrivals look late: 8.11

### Delivery time

Days from purchase to arrival at the customer, for delivered orders with a delivery date. Elapsed time, so 36 hours is 1.5 days.

- Average delivery time (days): **12.56**
- Starting the clock at the courier handover: 9.33

### Average review score

Average of review_score over review rows, 1 to 5. Do not join order_items first, because large orders would count more than once.

- Average review score: **4.09**
- Joining items first: 4.03

### Product category

The English name from category_names. Use a LEFT JOIN and show products with no category as 'uncategorised', so their sales are not lost.

- Revenue across all categories (R$): **13,221,498**
- An inner join, which drops products with no category: 13,050,771

### Period

Use order_purchase_timestamp. Months are complete only from January 2017 to August 2018, so compare years over the same months.

- Change in orders, 2017 to 2018 (%): **135.07**
- Comparing a full 2017 with a partial 2018: 19.76

### Active seller

A seller with at least one item in an order placed in the period.

- Active sellers in August 2018: **1,278**
- Counting every registered seller: 3,095

## Questions the data cannot answer

- Profit, margin or cost. There are no cost figures.
- Stock levels.
- Returns and refunds. Only an order's status is recorded.
- Customer age, gender, name or contact details.
- Website visits, conversion rate and marketing spend.
- Discounts and coupons. Vouchers appear only as a payment type.
- Product and seller names. Only ids and product categories exist.

## Changes made to the raw data

- Short table names, and the misspelt 'lenght' columns renamed to 'length'.
- Money stored as exact decimals instead of floating point.
- Added English names for 2 categories missing from the translation file (13 products).
- geolocation reduced from about 1 million points to one median point per zip prefix; 42 points outside Brazil dropped.
- Two seller_city values that are not cities (a number and an email address) set to NULL.
