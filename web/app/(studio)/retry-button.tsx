"use client";

import { RotateCw } from "lucide-react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";

export function RetryButton() {
  const router = useRouter();

  return (
    <Button variant="outline" size="xs" onClick={() => router.refresh()}>
      <RotateCw />
      Retry
    </Button>
  );
}
