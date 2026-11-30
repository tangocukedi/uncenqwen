import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva("button", {
  variants: { variant: {
    primary: "button-primary", secondary: "button-secondary", ghost: "button-ghost",
    destructive: "button-destructive",
  } },
  defaultVariants: { variant: "secondary" },
});

export function Button({
  className, variant, type = "button", ...props
}: ComponentProps<"button"> & VariantProps<typeof buttonVariants>) {
  return <button data-slot="button" type={type} className={cn(buttonVariants({ variant }), className)} {...props} />;
}
