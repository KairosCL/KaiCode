import * as rows from "@t3tools/client-runtime/thread-row-layout";
import { DEFAULT_STORED_SIDEBAR_ROW_LAYOUT } from "@t3tools/shared/sidebarRowLayout";

export * from "@t3tools/client-runtime/thread-row-layout";

const compact = {
  ...DEFAULT_STORED_SIDEBAR_ROW_LAYOUT,
  top: ["title", "time"],
  middle: [],
  bottom: ["projectIcon", "projectName", ...DEFAULT_STORED_SIDEBAR_ROW_LAYOUT.bottom],
};

export const DEFAULT_SIDEBAR_ROW_LAYOUT = rows.resolveSidebarRowLayout({}, compact);

const singleProjectLayout = rows.resolveSidebarRowLayout(
  {},
  {
    ...compact,
    bottom: DEFAULT_STORED_SIDEBAR_ROW_LAYOUT.bottom,
    hidden: [...compact.hidden, "projectIcon", "projectName"],
  },
);

export function resolveSidebarRowLayout(
  stored: rows.StoredSidebarRowLayout,
  singleProject = false,
) {
  // Keep the original placement of omitted items in older, partially saved layouts.
  return Object.keys(stored).length === 0
    ? singleProject
      ? singleProjectLayout
      : DEFAULT_SIDEBAR_ROW_LAYOUT
    : rows.resolveSidebarRowLayout(stored);
}

export const isDefaultSidebarRowLayout = (layout: rows.SidebarRowLayout) =>
  rows.isDefaultSidebarRowLayout(layout, compact);

export const storedSidebarRowLayout = (layout: rows.SidebarRowLayout) =>
  rows.storedSidebarRowLayout(layout, compact);

const SHARED_TEXT_CLASS_NAME = "min-w-0 max-w-max basis-0 grow-[100]";

/**
 * Text items split a crowded line evenly and give back what they don't need, so a short branch
 * keeps its full width beside a long project name. Spacers get only what the text leaves over.
 */
export function sidebarRowItemFlexClassName(token: rows.SidebarRowToken, titleStretches: boolean) {
  switch (token.id) {
    case "spacer":
      return "min-w-0 flex-1";
    case "title":
      // A crowded line still leaves the title a few characters.
      return titleStretches
        ? "min-w-12 basis-0 grow-[100]"
        : "min-w-12 max-w-max basis-0 grow-[100]";
    case "projectName":
      return SHARED_TEXT_CLASS_NAME;
    case "branch":
    case "environment":
      return token.form === "compact" ? "shrink-0" : SHARED_TEXT_CLASS_NAME;
    default:
      return "shrink-0";
  }
}
