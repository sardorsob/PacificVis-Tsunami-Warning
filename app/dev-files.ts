// Both Vite development servers can resolve paths from the workspace root.
// Keep default denials and never serve research inputs through generic file URLs.
export const devFiles = {
  deny: [".env", ".env.*", "*.{crt,pem,key,p12,pfx,cer,der}", ".npmrc", ".yarnrc.yml",
    "**/.git/**", "**/data/{raw,interim,processed}/**", "**/artifacts/eda/story/grid-scenarios-v1/**",
    "**/artifacts/eda/story/{regional-qc-v1,regional-probes-v1,regional-wave-v1,haida-dart-v1,point-grids-v1,tocopilla-long-v1,regional-dart-v1,sasz-v1,atico-hawaii-v1,grid-review-v1,grid-inventory-v1,sift-wave-v1,sift-pilot-v1,offshore-observations-v1,atico-pilot-v1,grid-alternatives-v1,fine-relief-v1,recovery-support-v1,grid-bathymetry-v1,grid-north-v1,finite-fault-v1,coastal-scale-v1,offshore-source-v1,compound-source-v1,aitape-source-v1}/**"],
};
