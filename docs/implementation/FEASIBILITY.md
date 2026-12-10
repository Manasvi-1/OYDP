# Development and Business Feasibility

The engine directory links to the private `/feasibility` worksheet. An authenticated tenant member can submit an initial capital cost and one to thirty annual periods of capital cost, operating cost and revenue. The API validates the inputs, calculates the three scenarios and returns the results to the requesting session. It has no worksheet datastore.

## API

`POST /v1/feasibility/worksheets/calculate` uses the active API bearer token and tenant context. The OpenAPI contract defines the complete request and response. Input currency is INR, money is expressed in whole paise, and rates are expressed in basis points. Individual money inputs are limited to ₹10 billion and rates to 0–100%. Negative amounts, fractions of a paise and unknown fields are rejected.

The calculator treats initial capital as a year-zero outflow. Each later period's net cash flow is revenue minus capital and operating costs, all treated as year-end cash flows. Profit is the undiscounted sum of those flows. Margin is profit divided by total revenue and is unavailable when revenue is zero. Break-even is the first year-end recovery after a cumulative deficit, or year zero when the balance never goes below zero. A later loss can take the cumulative balance below zero again.

NPV discounts year-end cash flows and includes the year-zero outflow. IRR is reported for cash flows with a single sign change and a root between −99.99% and 100,000% per year. Other cash-flow sequences receive an explicit status. Money calculations round to the nearest paise with ties to even. Margin and IRR are decimal percentages rounded to four places.

The downside increases each cost and reduces each receipt by the chosen sensitivity rate. The upside makes the opposite changes. The discount rate stays fixed across the three scenarios. The worksheet accepts assumptions supplied by the member and contains no regional rates, market forecasts or regulatory rules.
