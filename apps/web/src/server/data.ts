import "server-only";

import { cache } from "react";

import type { ApiResult } from "@/lib/api/failure";
import type { MetaAsOf } from "@/lib/api/types";

import { apiForRequest, handleUnauthorized } from "./auth";
import { settle } from "./api";

/**
 * GET /v1/meta/as-of once per request: the as-of date, the core window and the maturity
 * cut-off. Every page shows it (the data clock) and uses it for filter defaults.
 */
export const getMeta = cache(async (): Promise<ApiResult<MetaAsOf>> => {
  const api = await apiForRequest();
  const result = await settle(api.GET("/v1/meta/as-of"), "meta_as_of");
  if (!result.ok) await handleUnauthorized(result.failure);
  return result;
});
