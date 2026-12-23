// Both Vite development servers can resolve paths from the workspace root.
// Keep default denials and never serve research inputs through generic file URLs.
export const devFiles = {
  deny: [".env", ".env.*", "*.{crt,pem,key,p12,pfx,cer,der}", ".npmrc", ".yarnrc.yml",
    "**/.git/**", "**/data/{raw,interim,processed}/**", "**/artifacts/eda/story/grid-scenarios-v1/**"],
};
