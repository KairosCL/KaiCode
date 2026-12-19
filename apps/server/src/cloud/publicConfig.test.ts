import { assert, it } from "@effect/vitest";
import * as ConfigProvider from "effect/ConfigProvider";
import * as Effect from "effect/Effect";

import { makeCloudCliOAuthConfig, resolveRelayClientTracingConfig } from "./publicConfig.ts";

const provideEnv = (env: Readonly<Record<string, string>>) =>
  Effect.provide(ConfigProvider.layer(ConfigProvider.fromEnv({ env })));

it.effect("derives direct Clerk OAuth endpoints from statically injected public config", () =>
  Effect.gen(function* () {
    const config = yield* makeCloudCliOAuthConfig({
      clerkPublishableKeyFallback: "pk_test_Y2xlcmsuZXhhbXBsZS50ZXN0JA==",
      clerkCliOAuthClientIdFallback: "oauth_client_embedded",
    }).pipe(provideEnv({}));

    assert.deepEqual(config, {
      tokenEndpoint: "https://clerk.example.test/oauth/token",
      deviceAuthorizationEndpoint: "https://clerk.example.test/oauth/device_authorization",
      clientId: "oauth_client_embedded",
      loopbackPort: 34338,
      redirectUri: "http://127.0.0.1:34338/callback",
      scopes: ["openid", "profile", "email", "offline_access"],
    });
  }),
);

it("builds the relay tracer only after an opt-in or while the desktop reads the login shell", () => {
  const tracing = {
    tracesUrl: "https://traces.example.test/v1/traces",
    tracesDataset: "relay",
    tracesToken: "token",
  };
  assert.isNull(resolveRelayClientTracingConfig({}, tracing));
  assert.isNull(resolveRelayClientTracingConfig({ T3CODE_TELEMETRY_ENABLED: "false" }, tracing));
  assert.deepEqual(
    resolveRelayClientTracingConfig({ T3CODE_TELEMETRY_ENABLED: "true" }, tracing),
    tracing,
  );
  // A login-shell opt-in arrives after startup; relayTracing.allowedFor holds spans until then.
  assert.deepEqual(
    resolveRelayClientTracingConfig({ T3CODE_DESKTOP_SHELL_DISCOVERY_PENDING: "1" }, tracing),
    tracing,
  );
});
