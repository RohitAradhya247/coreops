---
title: Seller onboarding guide
slug: seller-onboarding
version: "1.1"
synthetic: true
---

> **Synthetic document, written for the CoreOps portfolio project.** The Marketplace is fictional. Fees, requirements and deadlines below are invented for the demo.

# Seller onboarding guide

## Who this guide is for

This guide is for businesses that want to sell on the Marketplace, and for the seller success team that brings them on. It covers eligibility, the documents needed, fees, the first 90 days, and the performance standards every seller is held to.

## Eligibility

A seller must:

- be a business registered in Brazil with a valid CNPJ;
- have a bank account in the business's name;
- be able to ship from an address in Brazil;
- sell only products allowed on the Marketplace (see prohibited products below).

Individuals selling occasional second-hand goods are not accepted.

## Documents and verification

### What to send

1. CNPJ registration card.
2. Proof of address for the shipping location, less than 90 days old.
3. Bank details (bank, branch, account) in the business's name.
4. Identity document of the legal representative.

### How long it takes

The seller success team checks documents within **3 business days**. Incomplete applications are returned with a list of what is missing; after 30 days without an answer, the application is closed.

## Fees

### Commission

The Marketplace charges a commission of **12% of the item price** on every item sold, plus a fixed fee of **BRL 5.00 per item**. Freight is not commissioned.

### Payment schedule

Sellers are paid **30 days after delivery** of each order, minus commission, fees and any refunds charged to the seller. Payments are made every Tuesday by bank transfer.

### Refunds charged to the seller

When a refund is due to the seller (damaged, defective or wrong item, late handling), the refund amount and the return freight are deducted from the next payment.

For a customer's change of mind, the Marketplace pays the return freight, so it is never charged to the seller. The item price is still deducted from the seller's payment once the returned item has arrived back at the seller's address: the seller gets the item back and the customer gets the money back.

## Listing products

### Categories

Every product must be listed in one category. The category decides where the product appears and which product rules apply. The most common categories on the Marketplace are bed, bath and table; health and beauty; sports and leisure; furniture and decor; computers and accessories; housewares; and watches and gifts.

### Listing quality

- At least **3 photos** on a white or neutral background.
- A title under 60 characters naming the product, the brand and the main attribute.
- Weight and dimensions of the packed product, which are used to quote freight. Wrong dimensions that raise freight costs are charged to the seller.

### Prohibited products

Medicines, weapons and ammunition, live animals, tobacco, counterfeit goods and anything that needs a licence the seller does not hold.

## The first 90 days

### Probation

A new seller is on probation for **90 days** from its first sale. During probation:

- the seller can list at most **200 products**;
- payments are held for **45 days** after delivery instead of 30;
- the seller success team checks the first **10 orders** for packaging and handling time.

### Leaving probation early

A seller with at least **50 delivered orders**, a late rate under **8%** and an average review score of at least **4.0** can ask to leave probation early.

## Performance standards

Every seller, after probation, is measured on its whole record to date, not month by month. The CoreOps data measures the two delivery and review standards the way the dashboards do:

- the **late rate** is the share of the seller's **mature delivered orders** in the core window that arrived after the estimated date, and its n is the number of those orders (`mature_delivered_orders`);
- the **average review score** is the mean score of reviews on the seller's mature orders in the core window, and its n is the number of those reviews (`mature_reviews`).

Mature orders are core-window orders placed long enough before the as-of date for delivery and review to have happened (see the metrics glossary). An order with items from several sellers counts in each of those sellers' figures.

| Measure | Standard | Action if missed |
|---|---|---|
| Late rate | 10% or less, with n of at least 30 mature delivered orders | Performance review and action plan |
| Average review score | 3.5 or more, with n of at least 30 mature reviews | Coaching call with seller success |
| Handling time | Handed to the carrier within 2 business days of payment approval | Warning, then review |
| Cancellation rate | 2% or less of orders | Warning, then listing limits |

Handling time and cancellation rate are checked by the seller success team case by case; CoreOps does not report them per seller. A measure with n under 30 is shown but not acted on: the sample is too small.

## Support for sellers

- Seller success answers seller questions within **1 business day**.
- Each seller has a dashboard with its sales (core window), late rate and review score (mature orders), each with its n.
- Disputes about a refund must be answered within **3 business days** (see the refund policy).

## Leaving the Marketplace

A seller can close its account with **30 days' notice**. Orders already placed must be shipped and supported; the final payment is made after the last order's refund window has passed.
