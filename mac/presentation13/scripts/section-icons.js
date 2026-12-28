function glyph86(text) {
  const groups = {
    guide: /reading these|limits of|how |assumption|about |what to|before you/i,
    secure: /secur|guard|integrity|proof|protect|integrity|safety|incident|recovery|alerts|sha-256|identity/i,
    server: /drive\s*\d|nas\b|server room/i,
    storage: /local storage|storage|file|disk|volume|apfs|block device|swap|bytes/i,
    download: /download|mirror|browser|transfer/i,
    network:
      /network|lan\b|port\b|ports|ether|wi-fi|bluetooth|connection|traffic|device|route|peer|ssh|gateway|wireless|link/i,
    gpu: /gpu|graphic|render/i,
    cpu: /cpu|processor|compute|core\b|apple m/i,
    memory: /memory|ram\b|resident|headroom/i,
    battery: /power|battery|charge|watt|adapter|energy/i,
    inference: /inference|model|qwen|token|prompt|client|runtime|context|glimmer|compression/i,
    time: /history|time|trend|last |phase|forecast|event|transition|stamp|duration|age\b/i,
    settings: /preference|decision|control|settings|policy|adaptive|limit|priorit|observe|planner/i,
    jobs: /process|launch|job|workload|queue|task|command|completion|candidate|exit|consumer/i,
  }
  return Object.keys(groups).find((k) => groups[k].test(text)) || 'flow'
}
