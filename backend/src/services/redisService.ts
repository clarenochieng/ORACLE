import Redis from "ioredis";
import { ActivityEvent } from "../types";

let pub: Redis;
let sub: Redis;

export function createRedisClients(url: string): void {
  pub = new Redis(url, { lazyConnect: true });
  sub = new Redis(url, { lazyConnect: true });
}

export function getPublisher(): Redis {
  return pub;
}

export function getSubscriber(): Redis {
  return sub;
}

export async function getActivityHistory(limit = 100): Promise<ActivityEvent[]> {
  const raw = await pub.lrange("oracle:activity:history", 0, limit - 1);
  return raw.map((s) => {
    try {
      return JSON.parse(s) as ActivityEvent;
    } catch {
      return null;
    }
  }).filter(Boolean) as ActivityEvent[];
}

export async function connect(): Promise<void> {
  await pub.connect();
  await sub.connect();
}
