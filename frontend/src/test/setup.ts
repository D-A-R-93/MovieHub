import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
});

// jsdom cannot run Next's image optimizer; render a plain image with the
// resolved src so tests can assert on the element without layout warnings.
vi.mock("next/image", () => ({
  default: function MockImage({
    src,
    alt,
    className,
  }: {
    src: string | { src: string };
    alt: string;
    className?: string;
  }) {
    const resolved = typeof src === "string" ? src : src.src;
    return createElement("img", { src: resolved, alt, className });
  },
}));
