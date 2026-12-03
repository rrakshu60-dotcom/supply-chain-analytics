# Data dictionary

Source: Kaggle `shashwatwork/dataco-smart-supply-chain-for-big-data-analysis` (descriptions from the vendor file `DescriptionDataCoSupplyChain.csv`). Mapping lives in `config/column_map.csv`.

| source | logical name | source column | required | type | vendor description | note |
|---|---|---|---|---|---|---|
| orders | `payment_type` | Type |  | text | Type of transaction made |  |
| orders | `actual_days` | Days for shipping (real) | yes | number | Actual shipping days of the purchased product |  |
| orders | `scheduled_days` | Days for shipment (scheduled) | yes | number | Days of scheduled delivery of the purchased product |  |
| orders | `profit_per_order` | Benefit per order |  | number | Earnings per order placed |  |
| orders | `delivery_status` | Delivery Status | yes | text | Delivery status of orders: Advance shipping , Late delivery , Shipping canceled , Shipping on time |  |
| orders | `late_delivery_risk` | Late_delivery_risk |  | number | Categorical variable that indicates if sending is late (1), it is not late (0). |  |
| orders | `category_id` | Category Id |  | text | Product category code |  |
| orders | `category_name` | Category Name | yes | text | Description of the product category |  |
| orders | `customer_city` | Customer City |  | text | City where the customer made the purchase |  |
| orders | `customer_country` | Customer Country |  | text | Country where the customer made the purchase |  |
| orders | `customer_email` | Customer Email |  | text | Customer's email | dropped (PII) |
| orders | `customer_fname` | Customer Fname |  | text | Customer name | dropped (PII) |
| orders | `customer_id` | Customer Id | yes | text | Customer ID |  |
| orders | `customer_lname` | Customer Lname |  | text | Customer lastname | dropped (PII) |
| orders | `customer_password` | Customer Password |  | text | Masked customer key | dropped (PII) |
| orders | `customer_segment` | Customer Segment | yes | text | Types of Customers: Consumer , Corporate , Home Office |  |
| orders | `customer_state` | Customer State |  | text | State to which the store where the purchase is registered belongs |  |
| orders | `customer_street` | Customer Street |  | text | Street to which the store where the purchase is registered belongs | dropped (PII) |
| orders | `department_name` | Department Name |  | text | Department name of store |  |
| orders | `market` | Market | yes | text | Market to where the order is delivered : Africa , Europe , LATAM , Pacific Asia , USCA |  |
| orders | `order_city` | Order City |  | text | Destination city of the order |  |
| orders | `order_country` | Order Country |  | text | Destination country of the order |  |
| orders | `order_date` | order date (DateOrders) | yes | date | Date on which the order is made |  |
| orders | `order_id` | Order Id | yes | text | Order code |  |
| orders | `order_item_discount` | Order Item Discount |  | number | Order item discount value |  |
| orders | `order_item_discount_rate` | Order Item Discount Rate |  | number | Order item discount percentage |  |
| orders | `order_item_id` | Order Item Id | yes | text | Order item code |  |
| orders | `order_item_product_price` | Order Item Product Price |  | number | Price of products without discount |  |
| orders | `order_item_profit_ratio` | Order Item Profit Ratio |  | number | Order Item Profit Ratio |  |
| orders | `order_item_quantity` | Order Item Quantity | yes | number | Number of products per order |  |
| orders | `sales` | Sales | yes | number | Value in sales |  |
| orders | `order_item_total` | Order Item Total |  | number | Total amount per order |  |
| orders | `order_profit` | Order Profit Per Order | yes | number | Order Profit Per Order |  |
| orders | `order_region` | Order Region | yes | text | Region of the world where the order is delivered :  Southeast Asia ,South Asia ,Oceania ,Eastern Asia, West Asia , West of USA , US Center , West Africa, Central Africa ,North Africa ,Western Europe ,Northern , Caribbean , South America ,East Africa ,Southern Europe , East of USA ,Canada ,Southern Africa , Central Asia ,  Europe , Central America, Eastern Europe , South of  USA |  |
| orders | `order_state` | Order State |  | text | State of the region where the order is delivered |  |
| orders | `order_status` | Order Status | yes | text | Order Status : COMPLETE , PENDING , CLOSED , PENDING_PAYMENT ,CANCELED , PROCESSING ,SUSPECTED_FRAUD ,ON_HOLD ,PAYMENT_REVIEW |  |
| orders | `product_id` | Product Card Id | yes | text | Product code |  |
| orders | `product_name` | Product Name | yes | text | Product Name |  |
| orders | `product_price` | Product Price |  | number | Product Price |  |
| orders | `shipping_date` | shipping date (DateOrders) |  | date |  |  |
| orders | `shipping_mode` | Shipping Mode | yes | text | The following shipping modes are presented : Standard Class , First Class , Second Class , Same Day |  |
| web_logs | `product_name` | Product | yes | text |  |  |
| web_logs | `category_name` | Category |  | text |  |  |
| web_logs | `log_timestamp` | Date | yes | date |  |  |
| web_logs | `department_name` | Department |  | text |  |  |
| web_logs | `ip_token` | ip |  | text |  |  |
| web_logs | `url` | url |  | text |  |  |

## Derived fields

| field | rule |
|---|---|
| days_late | actual_days − scheduled_days |
| is_late / is_on_time | days_late > 0 / ≤ 0 (reproduces vendor `Late_delivery_risk` on all non-excluded lines) |
| is_excluded_status | order_status in `excluded_order_statuses` (settings.json) |
| order_month / order_weekday / order_hour | from order_date |
| product_name_matched (web logs) | case/space-insensitive match of log product to order product master |