import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { Linking, Platform, Pressable, Settings, StyleSheet, Text, View } from 'react-native';

import { AnimatedBall } from './src/AnimatedBall';
import { ReanimatedBall } from './src/ReanimatedBall';
import { Scene } from './src/BallScene';
import { SCENE } from './src/scene';

type Mode = 'animated' | 'reanimated';

const MODES: Record<Mode, { title: string; detail: string }> = {
  animated: {
    title: 'RN Animated',
    detail: 'Core Animated, native driver, native loops',
  },
  reanimated: {
    title: 'Reanimated',
    detail: 'Reanimated 4, withRepeat + withTiming on the UI thread',
  },
};

const LAUNCH = launchArguments();

export default function App() {
  const [mode, setMode] = useState<Mode | null>(LAUNCH.mode);
  const [showMeters, setShowMeters] = useState(LAUNCH.meters);
  const [showHud, setShowHud] = useState(LAUNCH.hud);
  const [startDelayMs, setStartDelayMs] = useState(LAUNCH.startDelayMs);

  // A deep link such as bouncingballs://reanimated?meters=off opens a version directly, for
  // repeatable runs. `hud=off` hides the whole HUD, for screen recordings. `delay=3000` waits
  // 3 s before the first burst.
  useEffect(() => {
    const open = (url: string | null | undefined) => {
      const next = modeFromUrl(url);
      if (next) {
        setShowMeters(!/[?&]meters=off(&|#|$)/.test(url ?? ''));
        setShowHud(!/[?&]hud=off(&|#|$)/.test(url ?? ''));
        setStartDelayMs(Number(/[?&]delay=(\d+)/.exec(url ?? '')?.[1] ?? 0));
        setMode(next);
      }
    };
    Linking.getInitialURL().then(open);
    const subscription = Linking.addEventListener('url', (event) => open(event.url));
    return () => subscription.remove();
  }, []);

  if (mode) {
    return (
      <Scene
        key={mode}
        title={MODES[mode].title}
        Ball={mode === 'animated' ? AnimatedBall : ReanimatedBall}
        showMeters={showMeters}
        showHud={showHud}
        startDelayMs={startDelayMs}
        onExit={() => setMode(null)}
      />
    );
  }

  const total = SCENE.burstSize * SCENE.burstCount;

  return (
    <View style={styles.menu}>
      <Text style={styles.title}>Bouncing balls</Text>
      <Text style={styles.body}>
        {SCENE.burstCount} bursts of {SCENE.burstSize} balls, one every {SCENE.burstIntervalMs / 1000} s,{' '}
        {total} balls in total. Both versions use the same balls and the same motion model.
      </Text>
      {(Object.keys(MODES) as Mode[]).map((key) => (
        <Pressable
          key={key}
          onPress={() => setMode(key)}
          style={({ pressed }) => [styles.option, pressed && styles.optionPressed]}>
          <Text style={styles.optionTitle}>{MODES[key].title}</Text>
          <Text style={styles.optionDetail}>{MODES[key].detail}</Text>
        </Pressable>
      ))}
      <Text style={styles.note}>Measure on a release build. Expo Go and debug builds are slower.</Text>
      <StatusBar style="dark" />
    </View>
  );
}

/**
 * iOS launch arguments, for runs started from the command line (for example by `xctrace record
 * --launch` or `devicectl device process launch`): `-benchMode animated|reanimated`,
 * `-benchMeters off`, `-benchHud off`, and `-benchStartDelay <ms>`. iOS puts them in the
 * NSUserDefaults argument domain, which `Settings` reads.
 */
function launchArguments(): { mode: Mode | null; meters: boolean; hud: boolean; startDelayMs: number } {
  if (Platform.OS !== 'ios') {
    return { mode: null, meters: true, hud: true, startDelayMs: 0 };
  }
  const mode = Settings.get('benchMode');
  return {
    mode: mode === 'animated' || mode === 'reanimated' ? mode : null,
    meters: Settings.get('benchMeters') !== 'off',
    hud: Settings.get('benchHud') !== 'off',
    startDelayMs: Number(Settings.get('benchStartDelay') ?? 0) || 0,
  };
}

function modeFromUrl(url: string | null | undefined): Mode | null {
  const last = url?.split(/[?#]/)[0].split('/').filter(Boolean).pop();
  return last === 'animated' || last === 'reanimated' ? last : null;
}

const styles = StyleSheet.create({
  menu: {
    flex: 1,
    backgroundColor: SCENE.background,
    justifyContent: 'center',
    paddingHorizontal: 24,
    gap: 14,
  },
  title: {
    fontSize: 28,
    fontWeight: '700',
    color: '#1C1C1E',
  },
  body: {
    fontSize: 15,
    lineHeight: 21,
    color: '#3C3C43',
    marginBottom: 8,
  },
  option: {
    backgroundColor: '#FFFFFF',
    borderRadius: 14,
    paddingHorizontal: 16,
    paddingVertical: 14,
    gap: 2,
  },
  optionPressed: {
    opacity: 0.6,
  },
  optionTitle: {
    fontSize: 17,
    fontWeight: '600',
    color: '#1C1C1E',
  },
  optionDetail: {
    fontSize: 14,
    color: '#6C6C70',
  },
  note: {
    fontSize: 13,
    color: '#8E8E93',
    marginTop: 8,
  },
});
