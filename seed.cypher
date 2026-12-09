// Seed graph for the recall demo: one small agent fleet, one week of work.
// 3 agents, 5 decisions, 5 facts, 4 tasks, 2 PRs, 2 services.
// One decision superseded another, one task is blocked by a decision.

CREATE (:Person {id: 'p-billy', name: 'billy', text: 'billy', created_at: '2026-12-01'});
CREATE (:Person {id: 'p-codex', name: 'codex', text: 'codex', created_at: '2026-12-01'});
CREATE (:Person {id: 'p-archie', name: 'archie', text: 'archie', created_at: '2026-12-01'});

CREATE (:Fact {id: 'f1', text: 'Green CI alone does not prove a merge is safe', created_at: '2026-12-02'});
CREATE (:Fact {id: 'f2', text: 'Rebase round trips through the author cost hours', created_at: '2026-12-03'});
CREATE (:Fact {id: 'f3', text: 'An untagged image moved under a deploy and broke staging', created_at: '2026-12-04'});
CREATE (:Fact {id: 'f4', text: 'Debian trixie fixes arrive on no fixed schedule', created_at: '2026-12-05'});
CREATE (:Fact {id: 'f5', text: 'The runner host moved to 10.0.0.186 on Dec 1', created_at: '2026-12-01'});

CREATE (:Decision {id: 'd1', text: 'Merge on independent PASS plus exact-head green CI', created_at: '2026-12-07'});
CREATE (:Decision {id: 'd2', text: 'Pin production images by digest', created_at: '2026-12-06'});
CREATE (:Decision {id: 'd3', text: 'Rebase PRs through the Forgejo API, never wait on the author', created_at: '2026-12-08'});
CREATE (:Decision {id: 'd4', text: 'Wait for the PR author to rebase', created_at: '2026-12-02'});
CREATE (:Decision {id: 'd5', text: 'Rebuild the Studio image only after Debian ships trixie fixes', created_at: '2026-12-07'});

CREATE (:Task {id: 't1', text: 'Rebase the OddsOn PR queue', created_at: '2026-12-08'});
CREATE (:Task {id: 't2', text: 'Rebuild the Studio image', created_at: '2026-12-07'});
CREATE (:Task {id: 't3', text: 'Squash the 11 Studio CVEs', created_at: '2026-12-07'});
CREATE (:Task {id: 't4', text: 'Fix the analytics tracking', created_at: '2026-12-08'});

CREATE (:PR {id: 'pr1', text: 'PR #40: pin fixed Debian versions', created_at: '2026-12-08'});
CREATE (:PR {id: 'pr2', text: 'PR #459: analytics remediation', created_at: '2026-12-08'});

CREATE (:Service {id: 's1', text: 'forgejo-ci-01 runner host', created_at: '2026-12-01'});
CREATE (:Service {id: 's2', text: 'Studio container image', created_at: '2026-12-01'});

MATCH (d:Decision {id: 'd1'}), (p:Person {id: 'p-billy'}) CREATE (d)-[:DECIDED_BY]->(p);
MATCH (d:Decision {id: 'd1'}), (f:Fact {id: 'f1'}) CREATE (d)-[:BASED_ON]->(f);
MATCH (d:Decision {id: 'd1'}), (f:Fact {id: 'f2'}) CREATE (d)-[:BASED_ON]->(f);
MATCH (d:Decision {id: 'd2'}), (p:Person {id: 'p-billy'}) CREATE (d)-[:DECIDED_BY]->(p);
MATCH (d:Decision {id: 'd2'}), (f:Fact {id: 'f3'}) CREATE (d)-[:BASED_ON]->(f);
MATCH (d:Decision {id: 'd3'}), (p:Person {id: 'p-billy'}) CREATE (d)-[:DECIDED_BY]->(p);
MATCH (d:Decision {id: 'd3'}), (f:Fact {id: 'f2'}) CREATE (d)-[:BASED_ON]->(f);
MATCH (d:Decision {id: 'd3'}), (x:Decision {id: 'd4'}) CREATE (d)-[:SUPERSEDES]->(x);
MATCH (d:Decision {id: 'd4'}), (p:Person {id: 'p-billy'}) CREATE (d)-[:DECIDED_BY]->(p);
MATCH (d:Decision {id: 'd5'}), (p:Person {id: 'p-codex'}) CREATE (d)-[:DECIDED_BY]->(p);
MATCH (d:Decision {id: 'd5'}), (f:Fact {id: 'f4'}) CREATE (d)-[:BASED_ON]->(f);
MATCH (d:Decision {id: 'd5'}), (t:Task {id: 't2'}) CREATE (d)-[:BLOCKS]->(t);
MATCH (t:Task {id: 't1'}), (d:Decision {id: 'd3'}) CREATE (t)-[:DEPENDS_ON]->(d);
MATCH (t:Task {id: 't2'}), (s:Service {id: 's2'}) CREATE (t)-[:DEPENDS_ON]->(s);
MATCH (pr:PR {id: 'pr1'}), (t:Task {id: 't3'}) CREATE (pr)-[:FIXES]->(t);
MATCH (pr:PR {id: 'pr2'}), (t:Task {id: 't4'}) CREATE (pr)-[:FIXES]->(t);
MATCH (f:Fact {id: 'f1'}), (p:Person {id: 'p-billy'}) CREATE (f)-[:RECORDED_BY]->(p);
MATCH (f:Fact {id: 'f2'}), (p:Person {id: 'p-billy'}) CREATE (f)-[:RECORDED_BY]->(p);
MATCH (f:Fact {id: 'f3'}), (p:Person {id: 'p-billy'}) CREATE (f)-[:RECORDED_BY]->(p);
MATCH (f:Fact {id: 'f4'}), (p:Person {id: 'p-codex'}) CREATE (f)-[:RECORDED_BY]->(p);
MATCH (f:Fact {id: 'f5'}), (p:Person {id: 'p-archie'}) CREATE (f)-[:RECORDED_BY]->(p);
MATCH (t:Task {id: 't1'}), (p:Person {id: 'p-billy'}) CREATE (t)-[:RECORDED_BY]->(p);
MATCH (t:Task {id: 't2'}), (p:Person {id: 'p-codex'}) CREATE (t)-[:RECORDED_BY]->(p);
MATCH (t:Task {id: 't3'}), (p:Person {id: 'p-archie'}) CREATE (t)-[:RECORDED_BY]->(p);
MATCH (t:Task {id: 't4'}), (p:Person {id: 'p-billy'}) CREATE (t)-[:RECORDED_BY]->(p);
MATCH (pr:PR {id: 'pr1'}), (p:Person {id: 'p-codex'}) CREATE (pr)-[:RECORDED_BY]->(p);
MATCH (pr:PR {id: 'pr2'}), (p:Person {id: 'p-billy'}) CREATE (pr)-[:RECORDED_BY]->(p);
