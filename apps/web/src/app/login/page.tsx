"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useApp } from "@/components/providers/AppProvider";
import { AlertBanner, Button, Card, Input } from "@/components/ui/primitives";

export default function LoginPage() {
  const router = useRouter();
  const { user, authLoading, login } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && user) {
      router.replace("/dashboard");
    }
  }, [authLoading, user, router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      router.replace("/dashboard");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-background">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="w-10 h-10 rounded-md bg-accent flex items-center justify-center font-mono font-bold text-white text-lg mx-auto">
            TL
          </div>
          <h1 className="text-xl font-semibold text-text-primary">Sign in to TraceLens</h1>
          <p className="text-xs text-text-secondary">
            Understand the signal. Trace the cause.
          </p>
        </div>

        <Card className="p-6 space-y-4">
          {error && <AlertBanner variant="danger" message={error} onDismiss={() => setError(null)} />}

          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="Email Address"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="engineer@company.com"
            />
            <Input
              label="Password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
            />
            <Button type="submit" loading={submitting} className="w-full">
              Sign In
            </Button>
          </form>

          <p className="text-center text-xs text-text-secondary pt-2 border-t border-border">
            Need an account?{" "}
            <Link href="/register" className="text-accent hover:underline font-medium">
              Create one
            </Link>
          </p>
        </Card>
      </div>
    </div>
  );
}
