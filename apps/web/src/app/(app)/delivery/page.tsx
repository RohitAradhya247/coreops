import { PageHeader } from "@/components/page/page-header";
import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";

export default async function Page() {
  await requirePage("delivery");
  return <PageHeader page={pageById("delivery")} meta={await getMeta()} />;
}
