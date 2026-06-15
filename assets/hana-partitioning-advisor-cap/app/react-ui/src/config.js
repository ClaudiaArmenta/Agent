// Base URL for all CAP OData V4 API calls
// Uses relative path — works in dev (Vite proxy) and production (served by CAP)
export const API_BASE = '/PartitioningService';

// Safety ceiling constants for breach calculations
export const SAFETY_CEILING_ROWS = 1_490_000_000;  // 1.49B row ceiling
export const SAFETY_CEILING_MB   = 51_200;          // 50 GB in MB
