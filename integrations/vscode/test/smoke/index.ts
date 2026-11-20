// Loaded by the editor as extensionTestsPath (test/runSmoke.ts): the
// extension under development, in a window on a copy of the fixture.
import { runScenario } from './scenario';

export async function run(): Promise<void> {
  console.log('RPForge Script Checker — smoke test (development build)');
  await runScenario({ noticesReadable: true });
}
