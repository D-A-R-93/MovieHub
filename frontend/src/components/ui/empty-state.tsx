import * as React from "react";

import { cn } from "@/lib/utils";

type EmptyStateProps = {
  title: string;
  description: string;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
  testId?: string;
  headingLevel?: "h1" | "h2" | "h3";
};

function EmptyState({
  title,
  description,
  icon,
  action,
  className,
  testId,
  headingLevel = "h2",
}: EmptyStateProps) {
  const Heading = headingLevel;

  return (
    <div
      data-testid={testId}
      className={cn(
        "flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/15 bg-white/[0.02] px-6 py-12 text-center",
        className,
      )}
    >
      {icon ? (
        <span
          aria-hidden="true"
          className="mb-4 flex size-12 items-center justify-center rounded-2xl border border-white/10 bg-white/[0.04] text-muted-foreground [&_svg]:size-5"
        >
          {icon}
        </span>
      ) : null}
      <Heading
        className={cn(
          "font-semibold text-foreground",
          headingLevel === "h1" ? "text-2xl sm:text-3xl" : "text-lg",
        )}
      >
        {title}
      </Heading>
      <p className="mt-2 max-w-lg text-sm leading-7 text-muted-foreground">{description}</p>
      {action ? <div className="mt-6 flex flex-wrap justify-center gap-3">{action}</div> : null}
    </div>
  );
}

export { EmptyState };
