using System;
using ThunderRoad;
using UnityEngine;

namespace BasHarness
{
    /// <summary>
    /// Entry point. Does nothing unless the runner set BAS_HARNESS_SCENARIO (path of the scenario file).
    /// </summary>
    public sealed class HarnessScript : ThunderScript
    {
        public const string ScenarioEnv = "BAS_HARNESS_SCENARIO";
        public const string OutputEnv = "BAS_HARNESS_OUTPUT";

        private HarnessRunner _runner;

        public override void ScriptLoaded(ModManager.ModData modData)
        {
            base.ScriptLoaded(modData);
            var scenario = Environment.GetEnvironmentVariable(ScenarioEnv);
            if (string.IsNullOrEmpty(scenario))
            {
                Debug.Log("[BasHarness] inert: " + ScenarioEnv + " not set");
                return;
            }
            // A run must not stall when its window is not the focused one: on Windows the game runs beside whatever
            // the user does, or on a desktop of its own. Whether the game's own player settings already say so was
            // not read (they are inside data.unity3d).
            Application.runInBackground = true;
            _runner = new HarnessRunner(scenario, Environment.GetEnvironmentVariable(OutputEnv));
            GameManager.local.StartCoroutine(_runner.Run());
        }

        public override void ScriptUpdate()
        {
            _runner?.KeepCalibrated();
        }
    }
}
