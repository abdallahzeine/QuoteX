// The class-name helper the shadcn components import as `cn`.
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

// shadcn's class-name helper: join conditional classes, then let the last Tailwind utility win.
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
