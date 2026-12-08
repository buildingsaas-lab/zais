import { Suspense } from "react";

import { ApiStatus, ApiStatusFallback } from "@/app/api-status";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center p-6">
      <Card>
        <CardHeader>
          <CardTitle>Studio</CardTitle>
          <CardDescription>
            Turn a topic into a researched, fact-checked video plus repurposed posts.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Suspense fallback={<ApiStatusFallback />}>
            <ApiStatus />
          </Suspense>
        </CardContent>
      </Card>
    </main>
  );
}
