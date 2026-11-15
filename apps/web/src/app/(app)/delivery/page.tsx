import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";

export default async function Page() {
  await requirePage("delivery");
  return <h1 className="text-2xl font-semibold">{pageById("delivery").title}</h1>;
}
