import { useMe } from "./queries";

/**
 * Whether the server offers the assistant (`GET /me` assistant_enabled, ASSISTANT_ENABLED).
 * `undefined` while /me is loading; a missing field or a failed /me reads as off, as on
 * Android. The AI-free web launch turns it off (TZ 1.38): no navigation entry, no route.
 */
export function useAssistantEnabled(): boolean | undefined {
  const me = useMe();
  if (me.isPending) return undefined;
  return me.data?.assistant_enabled === true;
}
