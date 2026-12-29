// Optional primitives for a deterministic frame clock, without runtime dependencies.

function requireInteger(value, name, minimum) {
  if (!Number.isSafeInteger(value) || value < minimum) {
    throw new RangeError(`${name} must be a safe integer greater than or equal to ${minimum}`);
  }
}

// Frame ranges are half-open. The last visible frame reaches the endpoint.
export function segmentProgress(frame, startFrame, endFrame) {
  requireInteger(frame, "frame", Number.MIN_SAFE_INTEGER);
  requireInteger(startFrame, "startFrame", 0);
  requireInteger(endFrame, "endFrame", 1);
  if (endFrame <= startFrame) {
    throw new RangeError("The frame range must be non-empty");
  }
  if (frame < startFrame) return 0;
  if (frame >= endFrame - 1) return 1;
  return (frame - startFrame) / (endFrame - startFrame - 1);
}

// Convert exact source ticks to the first frame that is not before the event.
export function firstFrameAtOrAfterTick(tick, ticksPerSecond, fpsNumerator, fpsDenominator = 1) {
  requireInteger(tick, "tick", 0);
  requireInteger(ticksPerSecond, "ticksPerSecond", 1);
  requireInteger(fpsNumerator, "fpsNumerator", 1);
  requireInteger(fpsDenominator, "fpsDenominator", 1);
  const numerator = BigInt(tick) * BigInt(fpsNumerator);
  const denominator = BigInt(ticksPerSecond) * BigInt(fpsDenominator);
  const frame = (numerator + denominator - 1n) / denominator;
  if (frame > BigInt(Number.MAX_SAFE_INTEGER)) {
    throw new RangeError("The frame number exceeds the safe integer range");
  }
  return Number(frame);
}
