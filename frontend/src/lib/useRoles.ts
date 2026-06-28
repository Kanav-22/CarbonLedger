import { useAccount, useReadContracts } from "wagmi";
import { CONTRACTS, ROLE_IDS, CHAIN_ID } from "./contracts";

export type RoleKey = keyof typeof ROLE_IDS;

export interface Roles {
  isRegulator: boolean;
  isDeveloper: boolean;
  isAuditor: boolean;
  isOracle: boolean;
  isMonitor: boolean;
  isConnected: boolean;
  address?: `0x${string}`;
}

/** Reads the connected account's roles from the central RoleManager. */
export function useRoles(): Roles {
  const { address, isConnected } = useAccount();

  const { data } = useReadContracts({
    allowFailure: true,
    contracts: (Object.keys(ROLE_IDS) as RoleKey[]).map((role) => ({
      address: CONTRACTS.RoleManager.address,
      abi: CONTRACTS.RoleManager.abi,
      functionName: "hasRole",
      args: [ROLE_IDS[role], address ?? "0x0000000000000000000000000000000000000000"],
      chainId: CHAIN_ID,
    })),
    query: { enabled: Boolean(address) },
  });

  const val = (i: number) => Boolean(data?.[i]?.result);
  return {
    isRegulator: val(0),
    isDeveloper: val(1),
    isAuditor: val(2),
    isOracle: val(3),
    isMonitor: val(4),
    isConnected,
    address,
  };
}
