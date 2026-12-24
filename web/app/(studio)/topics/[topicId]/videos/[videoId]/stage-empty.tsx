import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

/** A stage the video hasn't reached yet: what happens here, and a link to what comes first. */
export function StageEmpty({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: { label: string; href: string };
}) {
  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{title}</h2>
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      {action && (
        <CardContent>
          <Button variant="outline" className="self-start" asChild>
            <Link href={action.href}>{action.label}</Link>
          </Button>
        </CardContent>
      )}
    </Card>
  );
}
