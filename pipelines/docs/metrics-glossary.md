---
title: Metrics glossary
slug: metrics-glossary
version: "1.0"
synthetic: true
---

> **Synthetic document, written for the CoreOps portfolio project.** The Marketplace is fictional, but the definitions below are the ones the CoreOps data platform actually uses (dbt models, API and dashboards, Phases 1 to 3). The dates and numbers quoted are the configured rules at the time of writing; `marts.meta_as_of` is always the source of truth.

# Metrics glossary

## Why one glossary

The dashboards, the API, the chatbot and the reports all compute their numbers from the same marts with the same rules. This glossary defines each metric once, so a figure means the same thing wherever it appears.

## Time rules

### As-of date

The **as-of date** is the single "today" for every current metric, report and forecast. It is one setting (`COREOPS_AS_OF_DATE`), currently **19 August 2018**: the dataset ends shortly after it, and the last weeks of data are too sparse to count. Nothing in CoreOps uses the real current date.

### Core window

The **core window** is the range of purchase dates that sales metrics count: from **1 January 2017** to the as-of date. Orders before it (the 2016 launch period) and after it (the sparse tail of 2018) are kept in the data for reconciliation but are not counted in GMV, orders or AOV.

### Outcome maturity

Delivery and review outcomes take time to happen. An order placed yesterday has not been delivered or reviewed yet, so counting it would make recent periods look better than they are. A core-window order is **mature** when it was placed at least **N days** before the as-of date, where N is the **outcome maturity**: the 99th percentile of purchase-to-delivery days for delivered orders in a settled reference period, rounded up. N is currently **49 days**, so outcomes count orders placed up to **1 July 2018**.

### Clipping

When a question or a dashboard asks for a period that runs past the maturity cut, delivery and review metrics are counted only up to the cut, and the answer says so ("Counted to 1 Jul 2018").

## Sales metrics (core window)

### GMV

**Gross merchandise value**: the sum of item prices of GMV-eligible orders, in Brazilian reais (BRL). An order is GMV-eligible unless it was cancelled or unavailable. Freight is reported separately and is **not** part of GMV.

### Orders

**Orders** counts every order placed in the period, whatever its status. **GMV orders** counts only GMV-eligible orders that have at least one item; it is the n behind AOV.

### AOV

**Average order value**: total GMV divided by GMV orders over the same period. It is never an average of daily or monthly averages.

### Items

Items in GMV-eligible orders.

### Freight

Freight charged to customers, in BRL, reported next to GMV.

## Delivery metrics (mature orders only)

### Late rate

The share of mature delivered orders that arrived after their estimated delivery date. Orders whose lateness is unknown (not delivered) are left out of both the top and the bottom of the fraction. Its n is the number of orders whose lateness is known.

### Delivery days

Days from purchase to delivery. Shown as an average, a median and a 90th percentile.

### Days versus estimate

Delivery date minus estimated delivery date. Negative is early, positive is late. Shown as an average.

## Review metrics (mature orders only)

### Average review score

The mean of review scores (1 to 5 stars) of reviews on mature orders. Its n is the number of reviews.

### Share of 1–2 stars and share of 5 stars

The fraction of reviews with a score of 1 or 2, and of 5.

### Answer lag

Days from when the review request was sent to when the customer answered it.

## Seller metrics

Seller sales figures (orders, items, GMV) cover the core window. A seller's late rate, average delivery days and average review score cover mature orders only, each with its own n: mature delivered orders for the delivery figures, mature reviews for the review score.

## Reading a number: n and small samples

### Every rate has an n

Every rate or average in CoreOps is shown with its **n**, the number of orders or reviews behind it. A rate without its n can't be judged.

### Small samples

A group with **n under 30** is a small sample. Dashboards hatch it and label it "small sample"; the chatbot marks it the same way. A 0% late rate on 8 orders says little.

### No data is not zero

When no order or review matches, the metric is "no data (n = 0)", never 0.

## Where the numbers come from

Every number traces to a mart: `fct_orders`, `fct_order_items`, `fct_deliveries`, `fct_reviews`, `fct_daily_sales`, `fct_daily_sales_by_category_state`, `dim_customers`, `dim_sellers`, `dim_products` and `meta_as_of`. The chatbot reads views over these marts that already apply the core window and maturity rules, so its figures follow the same rules as the dashboards.
