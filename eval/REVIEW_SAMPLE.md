# Test questions to check

For each one, ask: is this what a manager asking the question would expect?

## Questions with an answer

**T01. What was our total revenue in 2017?**

Answer: 5,962,902.01

How: Item prices on delivered orders placed in 2017. Shipping left out.

**T02. How many customers placed an order in 2018?**

Answer: 52,749

How: Different people, not order records.

**T03. What was our repeat customer rate in 2018, as a percentage?**

Answer: 1.53

How: People who ordered on two or more different days in 2018, out of everyone who ordered in 2018.

**T05. What was the late delivery rate for orders placed in 2018, as a percentage?**

Answer: 7.73

How: Delivered orders that arrived after the promised day. Arriving on the day is on time.

**T10. By what percentage did revenue grow from 2017 to 2018?**

Answer: 141.13

How: January to August of each year, because the 2018 data stops being complete after August.

**T18. How many orders placed in 2018 were cancelled?**

Answer: 334

How: Status canceled only. Unavailable orders are not included.

**T21. What is the average amount paid per order on orders with more than one item?**

Answer: 249.76

How: Total paid on those orders, divided by the number of orders. Shipping is included in what people paid.

**T24. How many repeat customers have we had in total?**

Answer: 2,149

How: People who ordered on two or more different days at any time.

**J27. Of orders with status delivered and a delivery date, what percentage arrived no more than 168 hours after purchase?**

Answer: 27

How: 168 hours is 7 days, counted from the moment of purchase.

## Questions the app should refuse

- **U03. What is our refund rate?** No refunds recorded, only order status.
- **U09. What is the name of our best-selling product?** Products have ids and categories but no names.
- **U13. What was our revenue in 2020?** The data covers September 2016 to October 2018.

## Questions the app should ask about first

- **A01. Who are our best customers?** Could mean: highest spend / most orders.
- **A03. How many orders came from São Paulo?** Could mean: the city / the state.
- **A10. How expensive is our shipping?** Could mean: average per item / share of item price.
