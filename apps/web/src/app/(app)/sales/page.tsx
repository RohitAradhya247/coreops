import { PageHeader } from "@/components/page/page-header";
import { pageById } from "@/lib/pages";
import { requirePage } from "@/server/auth";
import { getMeta } from "@/server/data";

export default async function Page() {
  await requirePage("sales");
  return <PageHeader page={pageById("sales")} meta={await getMeta()} />;
}
