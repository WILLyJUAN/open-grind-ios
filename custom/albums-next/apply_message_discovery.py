"""Tolerate absent visual hints without relaxing album access requirements."""
from pathlib import Path
import subprocess
import sys
ROOT = Path(sys.argv[1])
target = ROOT / "src/lib/model/messaging/messages.ts"
s = target.read_text(encoding="utf-8")
old = '''		...albumPreviewSchema.shape,
		...albumExpirationSchema.shape,
		coverUrl: mediaUrlSchema.nullable(),
		ownerProfileId: z.int().nonnegative().nullable(),
		isViewable: z.boolean(),
		hasVideo: z.boolean(),
		hasPhoto: z.boolean(),'''
new = '''		...albumPreviewSchema.shape,
		...albumExpirationSchema.shape,
		hasUnseenContent: z.boolean().optional().default(false),
		// Rendering hints must not turn a valid grant into an Unknown message.
		// The owner, viewability and expiration fields remain independently parsed.
		coverUrl: mediaUrlSchema.nullish().transform((url) => url || null).or(z.literal("").transform(() => null)),
		ownerProfileId: z.int().nonnegative().nullable(),
		isViewable: z.boolean(),
		hasVideo: z.boolean().optional().default(false),
		hasPhoto: z.boolean().optional().default(false),'''
if s.count(old) == 1:
    target.write_text(s.replace(old, new, 1), encoding="utf-8", newline="\n")
elif s.count(new) != 1:
    raise RuntimeError("Unexpected album message schema")
if "--stage" in sys.argv:
    subprocess.run(["git", "-C", str(ROOT), "add", "--", str(target.relative_to(ROOT))], check=True)
