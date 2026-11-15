/** Short names for the generated OpenAPI schema types (src/lib/api/schema.d.ts). */

import type { components } from "./schema";

type Schemas = components["schemas"];

export type Permission = Schemas["Permission"];
export type Role = Schemas["Role"];
export type Me = Schemas["MeResponse"];
export type MetaAsOf = Schemas["MetaAsOf"];
export type Scope = Schemas["Scope"];
export type SalesPoint = Schemas["SalesPoint"];
export type CategoryStateSales = Schemas["CategoryStateSales"];
export type CategoryStateGroup = Schemas["CategoryStateGroup"];
export type DeliverySummary = Schemas["DeliverySummary"];
export type DeliveryGroup = Schemas["DeliveryGroup"];
export type ReviewSummary = Schemas["ReviewSummary"];
export type ReviewGroup = Schemas["ReviewGroup"];
export type SellerRecord = Schemas["SellerRecord"];
export type PageInfo = Schemas["PageInfo"];
export type Grain = Schemas["Grain"];
export type ChatAnswer = Schemas["ChatAnswer"];
export type ChatHistoryTurn = Schemas["HistoryTurn"];
export type DocumentPage = Schemas["DocumentPage"];
export type ResultColumn = Schemas["ResultColumn"];
