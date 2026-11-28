import { NavigationBar } from 'expo-navigation-bar';
import { StatusBar } from 'expo-status-bar';
import { type ComponentType, useEffect, useMemo, useState } from 'react';
import { type LayoutChangeEvent, Pressable, StyleSheet, Text, View } from 'react-native';

import { useElapsedSeconds, useJsFps, useUiFrameStats } from './meters';
import { type BallSpec, createBalls, SCENE } from './scene';

type Props = {
  title: string;
  Ball: ComponentType<{ ball: BallSpec }>;
  showMeters: boolean;
  showHud: boolean;
  /** Time to wait before the first burst, so that measurements start after the app launch. */
  startDelayMs: number;
  onExit: () => void;
};

/**
 * The shared scene: it measures the screen, creates the balls, and shows one more burst every
 * 4 s. Only the `Ball` component differs between the two versions.
 */
export function Scene({ title, Ball, showMeters, showHud, startDelayMs, onExit }: Props) {
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const balls = useMemo(() => (size ? createBalls(size.width, size.height) : []), [size]);
  const bursts = useBurstCount(size !== null, startDelayMs);
  const visible = balls.slice(0, bursts * SCENE.burstSize);

  const onLayout = (event: LayoutChangeEvent) => {
    const { width, height } = event.nativeEvent.layout;
    setSize((current) => current ?? { width, height });
  };

  return (
    <View style={styles.root} onLayout={onLayout}>
      {visible.map((ball) => (
        <Ball key={ball.id} ball={ball} />
      ))}
      {size && showHud ? (
        <Hud title={title} ballCount={visible.length} showMeters={showMeters} onExit={onExit} />
      ) : null}
      {/* Full screen on Android too, as in the Exact version (system-bars-hidden). */}
      <StatusBar hidden />
      <NavigationBar hidden />
    </View>
  );
}

function useBurstCount(running: boolean, startDelayMs: number) {
  const [bursts, setBursts] = useState(0);

  useEffect(() => {
    if (!running) {
      return;
    }
    let timer: ReturnType<typeof setInterval> | undefined;
    const start = setTimeout(() => {
      setBursts(1);
      timer = setInterval(() => {
        setBursts((count) => {
          if (count + 1 >= SCENE.burstCount) {
            clearInterval(timer);
          }
          return Math.min(count + 1, SCENE.burstCount);
        });
      }, SCENE.burstIntervalMs);
    }, startDelayMs);
    return () => {
      clearTimeout(start);
      clearInterval(timer);
    };
  }, [running, startDelayMs]);

  return bursts;
}

type HudProps = { title: string; ballCount: number; showMeters: boolean; onExit: () => void };

function Hud({ title, ballCount, showMeters, onExit }: HudProps) {
  const [metersOn, setMetersOn] = useState(showMeters);
  const seconds = useElapsedSeconds();

  return (
    <View style={styles.hud} pointerEvents="box-none">
      <View style={styles.card}>
        <Text style={styles.line}>
          {title} · {ballCount} balls · {seconds} s
        </Text>
        {metersOn ? <Meters /> : <Text style={styles.dim}>Meters off</Text>}
        <View style={styles.buttons}>
          <Pressable onPress={onExit} hitSlop={12}>
            <Text style={styles.button}>Menu</Text>
          </Pressable>
          <Pressable onPress={() => setMetersOn((on) => !on)} hitSlop={12}>
            <Text style={styles.button}>{metersOn ? 'Hide meters' : 'Show meters'}</Text>
          </Pressable>
        </View>
      </View>
    </View>
  );
}

function Meters() {
  const jsFps = useJsFps();
  const ui = useUiFrameStats();

  return (
    <Text style={styles.line}>
      UI {ui.fps} fps · missed {ui.dropped} · JS {jsFps} fps
    </Text>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: SCENE.background,
    overflow: 'hidden',
  },
  hud: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    justifyContent: 'flex-end',
    alignItems: 'center',
    paddingBottom: 40,
  },
  card: {
    backgroundColor: 'rgba(255, 255, 255, 0.9)',
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 10,
    gap: 4,
    minWidth: 280,
  },
  line: {
    fontSize: 13,
    color: '#1C1C1E',
    fontVariant: ['tabular-nums'],
  },
  dim: {
    fontSize: 13,
    color: '#8E8E93',
  },
  buttons: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: 4,
  },
  button: {
    fontSize: 15,
    fontWeight: '600',
    color: '#007AFF',
  },
});
