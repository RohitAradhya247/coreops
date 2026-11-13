import { ApiStatus } from "@/components/api-status";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-8 px-6 py-16">
      <div className="flex flex-col gap-3">
        <h1 className="text-4xl font-semibold tracking-tight">CoreOps</h1>
        <p className="text-lg text-muted-foreground">
          AI operations platform for an e-commerce company: data, dashboards, a chatbot and agents
          in one place.
        </p>
        <div>
          <ApiStatus />
        </div>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Phase 0: scaffold</CardTitle>
          <CardDescription>
            The local stack (Postgres, API, web) and CI are in place. Data, dashboards, the chatbot
            and agents arrive in later phases.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Built on the Olist Brazilian E-Commerce Public Dataset (CC BY-NC-SA 4.0).
        </CardContent>
      </Card>
    </main>
  );
}
