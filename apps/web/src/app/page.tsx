"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useApp } from "@/components/providers/AppProvider";
import { LoadingState } from "@/components/ui/primitives";

export default function RootRedirectPage() {
  const router = useRouter();
  const { user, authLoading } = useApp();

  useEffect(() => {
    if (!authLoading) {
      router.replace(user ? "/dashboard" : "/login");
    }
  }, [authLoading, user, router]);

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-background">
      <div className="w-full max-w-sm">
        <LoadingState label="Initializing TraceLens..." />
      </div>
    </div>
  );
}
