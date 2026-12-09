package com.mes.acceptance;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class CommonCodeAcceptanceTest {
  @MockitoBean RedisConnectionFactory redis;
  @Autowired WebApplicationContext context;
  @Autowired JdbcTemplate jdbc;
  MockMvc mvc;
  @BeforeEach void setup() { mvc = MockMvcBuilders.webAppContextSetup(context).build(); }
  void save(String json) throws Exception {
    mvc.perform(post("/api/common-info/save").contentType(MediaType.APPLICATION_JSON).content(json));
  }
  String row(String group, String code) {
    return "{\"groupCode\":\""+group+"\",\"groupName\":\"group\",\"detailCode\":\""+code+"\",\"detailName\":\"detail\",\"useYn\":true}";
  }
  @Test void duplicateExistingCodeIsNotSaved() throws Exception {
    save("["+row("accept-group-1", "DUP")+"]");
    save("["+row("accept-group-1", "DUP")+"]");
    Integer count = jdbc.queryForObject("select count(*) from tb_common_detail d join tb_common_group g on d.group_sq = g.group_sq where g.group_code = 'accept-group-1' and d.detail_code = 'DUP'", Integer.class);
    assertThat(count).isEqualTo(1);
  }
  @Test void sameCodeInDifferentGroupsIsAllowed() throws Exception {
    save("["+row("accept-group-2", "SAME")+"]");
    save("["+row("accept-group-3", "SAME")+"]");
    Integer count = jdbc.queryForObject("select count(*) from tb_common_detail d join tb_common_group g on d.group_sq = g.group_sq where g.group_code in ('accept-group-2', 'accept-group-3') and d.detail_code = 'SAME'", Integer.class);
    assertThat(count).isEqualTo(2);
  }
}
