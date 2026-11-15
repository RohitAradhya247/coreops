import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";

export default async function Page() {
  await requirePage("sellers");
  return <h1 className="text-2xl font-semibold">{pageById("sellers").title}</h1>;
}
