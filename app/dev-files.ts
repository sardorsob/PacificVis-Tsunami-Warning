// Both Vite development servers can resolve paths from the workspace root.
// Keep default denials and never serve research inputs through generic file URLs.
export const devFiles = {
  deny: [".env", ".env.*", "*.{crt,pem,key,p12,pfx,cer,der}", ".npmrc", ".yarnrc.yml",
    "**/.git/**", "**/data/{raw,interim,processed}/**", "**/artifacts/eda/story/grid-scenarios-v1/**",
    "**/artifacts/eda/story/{grid-bathymetry-v1,grid-north-v1,finite-fault-v1,coastal-scale-v1,offshore-source-v1,compound-source-v1,aitape-source-v1}/**"],
};
