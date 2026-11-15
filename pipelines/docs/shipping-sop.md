---
title: Shipping and delivery standard operating procedure
slug: shipping-sop
version: "1.0"
synthetic: true
---

> **Synthetic document, written for the CoreOps portfolio project.** The Marketplace is fictional. The procedures, carriers' service levels and thresholds below are invented for the demo. The definitions of "late" and "delivery days" match how the CoreOps data platform computes them.

# Shipping and delivery standard operating procedure

## Purpose

This procedure describes how an order moves from payment to the customer's door, who is responsible at each step, how the delivery date promised to the customer is set, and how delivery performance is measured. Operations, sellers and support all follow it.

## The order journey

### 1. Purchase and payment approval

The customer places the order. Card payments are usually approved within minutes; boleto payments can take up to 3 business days to clear. The clock for the seller starts at **payment approval**, not at purchase.

### 2. Seller handling time

The seller must pack the order and hand it to the carrier within **2 business days of payment approval**. This is the seller's handling time. A seller who repeatedly misses it is reviewed under the seller performance rules below.

### 3. Carrier transit

Once the carrier scans the parcel, the order counts as "handed to the carrier". From here the carrier is responsible for transit. Typical transit times are:

- within the same state: 2 to 5 business days;
- between neighbouring states in the South and Southeast: 4 to 8 business days;
- to the North and Northeast from the Southeast: 8 to 20 business days.

Routes into the North (for example to Roraima, Amapá or Amazonas) are the slowest and the most variable.

### 4. Delivery

The carrier marks the order delivered. This date is the delivery date used everywhere: in refunds, in the late rate and in delivery days.

## The estimated delivery date

At checkout the customer sees an **estimated delivery date**. It is computed from the seller's handling time, the carrier's transit time for the route (seller state to customer state) and a safety margin. The estimate is a promise: support quotes it, and the late rate is measured against it.

Sellers cannot change the estimate after the purchase. If a delay is known in advance (stock, holiday, strike), the seller must tell support, which informs the customer before the estimated date.

## How delivery performance is measured

### Late

An order is **late** when it is delivered after its estimated delivery date. An order that has not been delivered is not counted as late or on time; its lateness is unknown.

### Delivery days

**Delivery days** are the days from purchase to delivery. They include the payment approval time, the seller's handling time and the carrier's transit time.

### Days versus estimate

**Days versus estimate** is the delivery date minus the estimated date. A negative number means early, a positive number means late.

### Mature orders only

An order placed recently may not have been delivered yet. Counting it would make recent months look faster and more on time than they are, because only the quick deliveries have arrived. So every delivery metric counts **mature orders only**: orders placed long enough before the as-of date that almost every delivery has had time to arrive. The waiting period is the outcome maturity, set from the data (see the metrics glossary). Recent orders are still counted for sales.

## Exceptions during transit

### Delays

If a parcel has had no carrier scan for **5 business days**, operations opens a trace with the carrier. Support tells the customer the order is being traced and gives a new date when the carrier provides one.

### Lost parcels

A parcel with no scan for **10 business days** after the trace is treated as lost. The seller either ships a replacement at its own cost or the customer is refunded under the refund policy.

### Damaged in transit

The customer reports damage under the refund policy. Operations files a claim with the carrier; the customer's refund never waits for the claim.

### Multi-seller orders

An order can contain items from more than one seller. Each seller ships its own items, so the customer may receive several parcels on different dates. For measurement, the order is delivered when the carrier marks it delivered, and the route uses the seller of the order's first item.

## Seller delivery performance rules

- A seller's **late rate** is the share of its mature delivered orders that arrived late.
- With at least **30 mature delivered orders**, a late rate above **10%** puts the seller under a performance review: the seller must send an action plan within 10 business days.
- A late rate above **20%** for two consecutive months suspends the seller's new listings until the rate falls below 10%.
- Sellers with fewer than 30 mature delivered orders are not reviewed on late rate; the sample is too small to judge.

## Reporting

The Delivery performance dashboard shows the late rate, delivery days and days versus estimate by month, customer state, seller state and route, each with its n. Operations reviews it every Monday. Routes with a late rate above 15% and at least 30 orders are discussed with the carrier at the monthly carrier meeting.
