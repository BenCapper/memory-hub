import { describe, expect, it, vi } from "vitest";
import {
  BUNDLED_GUIDANCE,
  GUIDANCE_URI,
  createGuidanceManager,
  formatGuidanceBlock,
  parseGuidanceVersion,
} from "../src/guidance.js";
import type { MemoryHubMcpClient } from "../src/types.js";

function mockClient(
  readResource: (uri: string) => Promise<string>,
): MemoryHubMcpClient {
  return {
    connect: vi.fn().mockResolvedValue(undefined),
    registerSession: vi.fn().mockResolvedValue({
      sessionId: "s",
      userId: "u",
      name: "n",
      scopes: [],
      projectMemberships: [],
    }),
    callMemory: vi.fn().mockResolvedValue({}),
    readResource: vi.fn(readResource),
    close: vi.fn().mockResolvedValue(undefined),
    isConnected: vi.fn().mockReturnValue(true),
    resetSession: vi.fn(),
  };
}

describe("parseGuidanceVersion", () => {
  it("reads the Version line", () => {
    expect(parseGuidanceVersion("# Title\n\nVersion: 2.3\n")).toBe("2.3");
  });

  it("returns unknown when the line is missing", () => {
    expect(parseGuidanceVersion("# Title\n")).toBe("unknown");
  });

  it("reads the bundled copy as version 1.0", () => {
    expect(parseGuidanceVersion(BUNDLED_GUIDANCE)).toBe("1.0");
  });
});

describe("formatGuidanceBlock", () => {
  it("wraps the guidance in a versioned, source-attributed block", () => {
    const block = formatGuidanceBlock({
      text: "Version: 3.1\n\n## Extract\n- rule",
      version: "3.1",
      source: "server",
    });
    expect(block).toContain('<memoryhub-extraction-guidelines version="3.1" source="server">');
    expect(block).toContain("## Extract");
    expect(block.trimEnd().endsWith("</memoryhub-extraction-guidelines>")).toBe(true);
  });
});

describe("createGuidanceManager", () => {
  it("serves the bundled copy before any refresh", () => {
    const manager = createGuidanceManager(
      mockClient(() => Promise.resolve("")),
      { info: vi.fn(), warn: vi.fn() },
    );
    const info = manager.get();
    expect(info.source).toBe("bundled");
    expect(info.version).toBe("1.0");
    expect(info.text).toBe(BUNDLED_GUIDANCE);
  });

  it("refreshes from the server resource", async () => {
    const client = mockClient(async (uri) => {
      expect(uri).toBe(GUIDANCE_URI);
      return "# MemoryHub Extraction Guidelines\n\nVersion: 9.9\n";
    });
    const logger = { info: vi.fn(), warn: vi.fn() };
    const manager = createGuidanceManager(client, logger);

    const info = await manager.refresh();
    expect(info).toEqual({
      text: "# MemoryHub Extraction Guidelines\n\nVersion: 9.9\n",
      version: "9.9",
      source: "server",
    });
    expect(manager.get().source).toBe("server");
    expect(logger.warn).not.toHaveBeenCalled();
  });

  it("falls back to the bundled copy with an explicit diagnostic", async () => {
    const client = mockClient(() =>
      Promise.reject(new Error("resource unavailable")),
    );
    const logger = { info: vi.fn(), warn: vi.fn() };
    const manager = createGuidanceManager(client, logger);

    const info = await manager.refresh();
    expect(info.source).toBe("bundled");
    expect(info.version).toBe("1.0");
    expect(logger.warn).toHaveBeenCalledWith(
      expect.stringContaining(GUIDANCE_URI),
    );
    expect(logger.warn).toHaveBeenCalledWith(
      expect.stringContaining("resource unavailable"),
    );
  });

  it("rejects empty resource content as a failure, not silent success", async () => {
    const client = mockClient(async () => "  \n");
    const logger = { info: vi.fn(), warn: vi.fn() };
    const manager = createGuidanceManager(client, logger);

    const info = await manager.refresh();
    expect(info.source).toBe("bundled");
    expect(logger.warn).toHaveBeenCalledWith(
      expect.stringContaining("no text content"),
    );
  });
});
