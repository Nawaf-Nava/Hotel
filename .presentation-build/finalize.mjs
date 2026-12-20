import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { finalizePresentation } from '/home/nawaf/.codex/plugins/cache/openai-primary-runtime/presentations/26.1218.11356/skills/presentations/container_tools/artifact_tool_utils.mjs';
const workspaceDir='/home/nawaf/Hotel';
const result=await finalizePresentation({
 requestedContentSlideCount:25,
 workspaceDir,
 candidatePath:path.join(workspaceDir,'.presentation-build/candidate.pptx'),
 finalPath:path.join(workspaceDir,'project-documentation/07_final_submission/FINAL_PROJECT_PRESENTATION_PHASE4_UPDATED.pptx'),
 pythonExecutable:'/home/nawaf/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',
 integrityValidatorPath:'/home/nawaf/.codex/plugins/cache/openai-primary-runtime/presentations/26.1218.11356/skills/presentations/container_tools/inspect_presentation_package_integrity.py',
 layoutValidatorPath:'/home/nawaf/.codex/plugins/cache/openai-primary-runtime/presentations/26.1218.11356/skills/presentations/container_tools/inspect_presentation_layout_geometry.py',
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--cover-role','cover','--validate-bullet-geometry'],
 fontPolicy:{basis:'default'},
 verifyArtifactToolImport:true,
 receiptPath:path.join(workspaceDir,'.presentation-build/FINAL_PROJECT_PRESENTATION_PHASE4_UPDATED.validation.json'),
});
console.log(JSON.stringify(result));
