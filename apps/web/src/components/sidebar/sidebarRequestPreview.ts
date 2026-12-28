import { useAtomSet } from "@effect/atom-react";
import { scopedThreadKey } from "@t3tools/client-runtime/environment";
import type {
  ThreadPendingApproval,
  ThreadPendingUserInput,
} from "@t3tools/client-runtime/state/thread-requests";
import type { ScopedThreadRef } from "@t3tools/contracts/environment";
import * as Atom from "effect/reactivity/Atom";
import { useEffect } from "react";

// Reading thread detail would open a server subscription. Only chat publishes a short
// preview, retained while the request is visible in chat or the sidebar.
const previews = Atom.family((_key: string) =>
  Atom.make<string | null>(null).pipe(Atom.setIdleTTL(0)),
);

export function requestPreviewAtom(ref: ScopedThreadRef, requestId: string | undefined) {
  return previews(JSON.stringify([scopedThreadKey(ref), requestId]));
}

export function requestPreviewText(request: ThreadPendingApproval | ThreadPendingUserInput) {
  if ("questions" in request) {
    const question = request.questions[0]?.question.trim();
    if (
      !question ||
      /https?:|[=@]|[\w-]{24,}|password|secret|token|api[ _-]?key|bearer|contraseña|clave/iu.test(
        question,
      )
    )
      return null;
    return question.split(/\r?\n/, 1)[0]!.slice(0, 120);
  }
  // Never echo arbitrary command arguments, environment assignments or shell scripts.
  if (request.requestKind !== "command") return null;
  const match =
    /^(?:git (?:status|diff|log|add|commit|push|pull|fetch|show|branch)|(?:vp|npm|pnpm|yarn|bun|cargo|go) (?:test(?: run)?|build|run|install|check|lint|fmt)|pytest|ls|pwd|rg|curl|docker|python3|node)(?=\s|$)/.exec(
      request.detail?.trim() ?? "",
    );
  return match ? match[0] + (match[0] === match.input ? "" : " …") : null;
}

export function usePublishRequestPreview(
  ref: ScopedThreadRef,
  request: ThreadPendingApproval | ThreadPendingUserInput | undefined,
) {
  const publish = useAtomSet(requestPreviewAtom(ref, request?.requestId));
  // oxlint-disable-next-line t3code/no-unreasoned-state-sync -- Publish only requests already loaded by the chat to the sidebar's local atom.
  useEffect(() => {
    if (request) publish(requestPreviewText(request));
  }, [publish, request]);
}
