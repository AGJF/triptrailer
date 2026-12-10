/** Scene kit ids and sizes. The Director picks ids from the backend SCENE_KIT; unknown ids fall back. */

/** Every scene is drawn on a 1600 × 900 canvas; the ground line is at y = 720. */
export const SCENE_W = 1600;
export const SCENE_H = 900;
export const GROUND_Y = 720;

export type BackgroundKind = "outdoor" | "indoor";

/** The Director's background ids mapped onto the two drawn backgrounds. */
export const BACKGROUND_IDS: Record<string, BackgroundKind> = {
  city: "outdoor", airport: "outdoor", ski_slope: "outdoor", beach: "outdoor",
  indoor: "indoor", hospital: "indoor", hotel: "indoor",
};

/** Any unknown id falls back to the generic outdoor (city) background, so the player never crashes. */
export const backgroundKind = (id: string): BackgroundKind => BACKGROUND_IDS[id] ?? "outdoor";

export type Pose = "standing" | "hurt" | "happy";

/** The Director's pose ids mapped onto the three drawn poses; unknown ids stand. */
export const POSE_IDS: Record<string, Pose> = { standing: "standing", hurt: "hurt", worried: "hurt", happy: "happy" };
export const poseFor = (id: string): Pose => POSE_IDS[id] ?? "standing";

/** The Director's prop ids; each one is drawn in props.tsx. Unknown ids draw nothing. */
export const PROP_IDS = [
  "suitcase", "plane", "phone", "camera", "receipt", "passport", "snowboard", "car", "scale", "magnifier",
] as const;
