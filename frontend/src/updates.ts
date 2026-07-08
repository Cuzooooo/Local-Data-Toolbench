export interface UpdateManifest {
  version?: string;
  notes?: string | string[];
  download_url?: string;
  downloadUrl?: string;
  release_url?: string;
  releaseUrl?: string;
}

export interface UpdateInfo {
  version: string;
  notes: string;
  downloadUrl: string;
}

export const CURRENT_APP_VERSION = (
  import.meta.env.VITE_APP_VERSION ?? "0.1.0"
).trim();

export const UPDATE_MANIFEST_URL = (
  import.meta.env.VITE_UPDATE_MANIFEST_URL ?? ""
).trim();

function numericVersionParts(version: string): number[] {
  return version
    .trim()
    .replace(/^v/i, "")
    .split(/[.-]/)
    .map((part) => Number.parseInt(part, 10))
    .filter((part) => Number.isFinite(part));
}

export function isNewerVersion(candidate: string, current: string): boolean {
  const candidateParts = numericVersionParts(candidate);
  const currentParts = numericVersionParts(current);
  const length = Math.max(candidateParts.length, currentParts.length);

  for (let index = 0; index < length; index += 1) {
    const candidatePart = candidateParts[index] ?? 0;
    const currentPart = currentParts[index] ?? 0;

    if (candidatePart > currentPart) {
      return true;
    }
    if (candidatePart < currentPart) {
      return false;
    }
  }

  return false;
}

function manifestNotes(notes: UpdateManifest["notes"]): string {
  if (Array.isArray(notes)) {
    return notes.filter(Boolean).join("\n");
  }
  return notes?.trim() ?? "";
}

function manifestDownloadUrl(manifest: UpdateManifest): string {
  return (
    manifest.download_url ??
    manifest.downloadUrl ??
    manifest.release_url ??
    manifest.releaseUrl ??
    ""
  ).trim();
}

export async function checkForUpdate(
  manifestUrl = UPDATE_MANIFEST_URL,
  currentVersion = CURRENT_APP_VERSION
): Promise<UpdateInfo | null> {
  if (!manifestUrl) {
    return null;
  }

  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 5000);

  try {
    const response = await fetch(manifestUrl, {
      cache: "no-store",
      signal: controller.signal
    });

    if (!response.ok) {
      return null;
    }

    const manifest = (await response.json()) as UpdateManifest;
    const latestVersion = manifest.version?.trim();
    const downloadUrl = manifestDownloadUrl(manifest);

    if (!latestVersion || !downloadUrl || !isNewerVersion(latestVersion, currentVersion)) {
      return null;
    }

    return {
      version: latestVersion,
      notes: manifestNotes(manifest.notes),
      downloadUrl
    };
  } catch {
    return null;
  } finally {
    window.clearTimeout(timeout);
  }
}
