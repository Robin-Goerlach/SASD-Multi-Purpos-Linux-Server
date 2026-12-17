"""Execution allowlist for reviewed diagnostic bytes, separate from discovery.

A matching digest pins code identity, not authorization or lab acceptance.
Update only after reviewing the entire playbook and its result contract.
"""
REVIEWED = {
    "diagnose/security/integrity-alert": "fc3cd60ebcdec3fbd97adcf80eccc71587ce31c504369226ccbb89fc9e39af5b",
    "diagnose/security/process-autostart": "1f72d6e22c3294c30ef5eda656ac9f698a6cc9273420ededb50a91ba39771422",
    "diagnose/security/authorized-keys": "b73c54f80533cf4dff35323be6bc6305a91000d32bb29eb75288a2ac1e5d7bd1",
    "diagnose/security/privileged-accounts": "500a0913371fdcd62c56ffd7af79182d57a9ce6f342335130ad101eb14e64673",
    "diagnose/security/outgoing-connections": "3f357c615dfca692efa2e8f1c3a98e089a067a3e9a08b2f6999f52d17795168e",
    "diagnose/security/ssh-authentication": "26c60bc633b410a4687f3ebd1ebd9a0a4789c7c653ecdce08d2f9ee4f8bac317",
    "diagnose/network/redundant-paths": "c184e5ebc2b43740f2e03ee34cca8892bbd80304a92088d58205c81187672aa3",
    "diagnose/network/sasd-ap-status": "ad75d34e8374edbe7c00b2e1fd907cb4df341566f9610febe45c2ab5bff5b9bb",
    "diagnose/filesystem/disk-usage": "f06c1caaaea9fc3568e8fe8441761ba8707db52ba3e7c1b0aa5bc69c017cd943",
    "diagnose/filesystem/root-breakdown": "6767fe2ce56ddf5dcbb527431135850b317d40b33648aa0e565fd910904d1ccb",
    "diagnose/filesystem/tmp-usage": "c0509dd2ef69f6f6bfc8ff33fb67575870cf109a676937a6814bfdc54a06facc",
    "diagnose/filesystem/deleted-open-files": "294343e3767177ae0a05b2a44b1ffd1e493c912fec48e07c5d11444d7269cfca",
    "diagnose/filesystem/block-devices": "c8587e537ad103cff1394a4ba9a182cbfb02b3019c31dd4c6a0df5eb2a1020c0",
    "diagnose/cpu/load": "d920f3dafd3d2a6b9cf1061abcf300093de536b698268b754f29a602216887f6",
    "diagnose/cpu/processes": "beaf09c1be307cb6035ba3b0b87ca78ce7f7bc7fbb9e6ea4280b5976d282d22e",
    "diagnose/cpu/io-wait": "49d660e67c13fa6446a6cdd015d6f408935adead3a0d5acf9c67ed086e419aea",
    "diagnose/memory/usage": "cd65fb77096ed391ea41f7ac63c219cc2996aebb43f2ea409003fd72aac164ce",
    "diagnose/memory/processes": "e641275aa9a79bb05a483336806b513aeb09a85191678d4ac00fbaa1ffb78ed8",
    "diagnose/memory/oom-events": "a758c7d33e032c68600fa6301639a9ecf87fd378711a2d1c2e4e65de25e9d1ea",
    "diagnose/services/failed-units": "927f35b574c17dd7d35590d54c6d50c1b125396713b5cf11c6bf92b6c76644a4",
    "diagnose/services/timers": "63b9170f8c80984a30e832efdcb3be8e23cbe8daba335e3765a4adc6e0db21e1",
    "diagnose/logging/journal-usage": "6c578ce149b3a034e7ff6873c5b7499628576e6bab85e431841e93b0825614a5",
    "diagnose/network/interfaces": "9d2884adc2042584f07e920c731b261e1534182f460de7c2cfe912b2a6d314cd",
    "diagnose/network/routes": "dbc045914352a4386b5a5b61ca45e0a22ef36301ad9965d99f0bf8a59e4fb9e5",
    "diagnose/network/listeners": "ea277faaae21d1a6b07007189e7e4793dbe0464ed012c5379917cb95e531e96a",
    "diagnose/network/dns-local": "b54b12de6c86777b8b6b80e164c689dcedbbe3d26afc7993282757895017bf2c",
    "diagnose/network/time-sync": "c8172f7a6c4eab2ed57e72da61e3b76aca85f1c7ef295be60dab21554a781eb3",
    "diagnose/security/firewall-status": "8f40840cb529e583cb97e485490deb0ffbfe5da70bad0dcd08b2ec41c886511f",
    "diagnose/packages/debian-health": "040ec4bae1ee3f6c29341b1089c2a1fdf775123a6eb7781a71136529de5abfac",
    "diagnose/hardware/kernel-errors": "f535bab93760164cc104d6946d1c1367b133c72927520507eb8e79d08dfbe092",
    "diagnose/system/uptime": "a87776b8edafd8e768d9a4e8379e7f0ecac60e219eebeff7ad516922b22ac62d",
    "diagnose/system/pressure": "13798d1ea70d47c225cfe5ab9dfdbd2b3006d1e46fb52e3d8df4d2dec1b949d3",
    "diagnose/packages/reboot-hints": "042a53ae7268cee86c2915fbf605f2a11fe25892d6e971d2e9fc16050e53d7ee",
    "diagnose/hardware/raid-status": "dde1827f4306b7c00f1c966701d4806a5fb2580b7cb92d1138cbc3d5fe2ebc54",
    "diagnose/logging/rotation-status": "df2cd8843fbb86cfbbfce8df672e039f429fa476a7569e613ce502794a029650",
    "diagnose/system/process-limits": "7cf7de71a7b36293b2b8b2422e4ef2863dacb1e55a7bc37ba9ba6bb68a777d7e",
}
TASKS = (
    "Require exactly one inventory target",
    "Run bounded read-only probes",
    "Report each probe and return code",
    "Fail if a required probe did not complete",
)
