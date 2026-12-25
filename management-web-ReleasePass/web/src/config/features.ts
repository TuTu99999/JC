export const isMockMode = import.meta.env.VITE_API_MODE === 'mock'
export const verificationLab = import.meta.env.DEV && (isMockMode || import.meta.env.VITE_VERIFICATION_LAB === 'true')

export const features = {
  members: true,
  apkCompare: true,
  verification: true,
  dualApproval: true,
  releaseFreeze: true,
  runnerList: true,
} as const
