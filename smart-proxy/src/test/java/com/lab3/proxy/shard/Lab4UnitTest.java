package com.lab3.proxy.shard;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

class Lab4UnitTest {
    private final ShardRouter router = new ShardRouter();

    @Test
    void routesNewPostToTheAuthorsBloc() {
        String userId = router.extractUserId("{\"text\":\"Salut!\",\"userId\":\"a\"}", null);
        assertEquals("2", router.getBlocIdForUser(userId));
    }

    @Test
    void decodesTheQueryBeforeSelectingTheBloc() {
        String userId = router.extractUserId("{\"userId\":\"other\"}", "page=1&userId=Ana+Pop%2B");
        assertEquals("Ana Pop+", userId);
        assertEquals(router.getBlocIdForUser("Ana Pop+"), router.getBlocIdForUser(userId));
    }

    @Test
    void decodesEscapedJsonCharactersInTheAuthorId() {
        assertEquals("a\"b", router.extractUserId("{\"userId\":\"a\\\"b\"}", null));
    }

    @Test
    void leavesInvalidAuthorInputsUnscoped() {
        assertNull(router.extractUserId("{\"userId\":42}", null));
        assertNull(router.extractUserId("{\"userId\":", null));
        assertNull(router.extractUserId(null, "userId=%zz"));
        assertNull(router.getBlocIdForUser(""));
    }

    @Test
    void minimumIntegerHashStillProducesAValidBloc() {
        assertEquals(Integer.MIN_VALUE, "polygenelubricants".hashCode());
        assertEquals(2, router.getShardIndex("polygenelubricants"));
        assertEquals("3", router.getBlocIdForUser("polygenelubricants"));
    }
}
