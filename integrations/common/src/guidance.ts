import type { MemoryHubMcpClient } from "./types.js";
import bundledGuidance from "../extraction-guidelines.md?raw";

/**
 * URI of the read-only extraction-guidance resource exposed by the
 * MemoryHub MCP server (#687). A resource, not a tool: hosts read it.
 */
export const GUIDANCE_URI = "memoryhub://extraction-guidelines";

/** The guidance copy bundled with the plugin build, used as offline fallback. */
export const BUNDLED_GUIDANCE: string = bundledGuidance;

/** Marker for the injected guidance block; used for idempotency checks. */
export const GUIDANCE_BLOCK_MARKER = "<memoryhub-extraction-guidelines";

const VERSION_RE = /^Version:\s*(.+)$/m;

export interface GuidanceInfo {
  text: string;
  version: string;
  source: "server" | "bundled";
}

export interface GuidanceLogger {
  info(message: string): void;
  warn(message: string): void;
}

export interface GuidanceManager {
  /**
   * Fetch the guidance from the server resource and cache it. Never
   * throws: on failure it keeps the current (bundled) copy and logs an
   * explicit diagnostic so a missing resource is never a silent no-op.
   */
  refresh(): Promise<GuidanceInfo>;
  /** Return the cached guidance (bundled copy until refresh succeeds). */
  get(): GuidanceInfo;
}

export function parseGuidanceVersion(text: string): string {
  const match = VERSION_RE.exec(text);
  return match?.[1]?.trim() ?? "unknown";
}

/** Wrap guidance text in a stable, versioned block for system-prompt injection. */
export function formatGuidanceBlock(info: GuidanceInfo): string {
  return [
    `${GUIDANCE_BLOCK_MARKER} version="${info.version}" source="${info.source}">`,
    "Follow this guidance when writing to or extracting memories.",
    "",
    info.text.trim(),
    "</memoryhub-extraction-guidelines>",
    "",
  ].join("\n");
}

export function createGuidanceManager(
  client: MemoryHubMcpClient,
  logger: GuidanceLogger,
): GuidanceManager {
  let current: GuidanceInfo = {
    text: BUNDLED_GUIDANCE,
    version: parseGuidanceVersion(BUNDLED_GUIDANCE),
    source: "bundled",
  };

  async function refresh(): Promise<GuidanceInfo> {
    try {
      const text = await client.readResource(GUIDANCE_URI);
      if (!text.trim()) {
        throw new Error("resource returned no text content");
      }
      current = {
        text,
        version: parseGuidanceVersion(text),
        source: "server",
      };
      logger.info(
        `extraction guidance loaded from server (version ${current.version})`,
      );
    } catch (error) {
      logger.warn(
        `could not retrieve ${GUIDANCE_URI}: ` +
          `${error instanceof Error ? error.message : "unknown error"}; ` +
          `using bundled guidance (version ${current.version})`,
      );
    }
    return current;
  }

  return { refresh, get: () => current };
}
