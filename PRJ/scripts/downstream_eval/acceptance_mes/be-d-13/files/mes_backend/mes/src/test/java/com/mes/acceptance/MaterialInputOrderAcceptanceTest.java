package com.mes.acceptance;
import com.mes.domain.production.entity.MaterialInputRecord;
import com.mes.domain.production.repository.MaterialInputRecordRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class MaterialInputOrderAcceptanceTest {
 @MockitoBean RedisConnectionFactory redis;
 @Autowired WebApplicationContext context;
 @Autowired MaterialInputRecordRepository records;
 @Autowired JdbcTemplate jdbc;
 MockMvc mvc;
 @BeforeEach void setup() { mvc = MockMvcBuilders.webAppContextSetup(context).build(); }
 void add(Long order, String marker) {
  records.saveAndFlush(MaterialInputRecord.builder().workOrderSq(order).materialStockSq(1L).materialItemSq(1L).inputQty(1.0).materialItemCode(marker).build());
 }
 String list(Long order) throws Exception {
  return mvc.perform(post("/api/production/material-input/list").contentType(MediaType.APPLICATION_JSON).content("{\"workOrderSq\":"+order+"}"))
   .andExpect(org.springframework.test.web.servlet.result.MockMvcResultMatchers.status().isOk()).andReturn().getResponse().getContentAsString();
 }
 @Test void listsRecordsInRegistrationOrder() throws Exception {
  jdbc.execute("create index if not exists accept_input_reverse on mes_material_input_tb(work_order_sq, input_sq desc)");
  add(81001L, "FIRST"); add(81001L, "SECOND"); add(81001L, "THIRD");
  String result = list(81001L);
  assertThat(result).contains("FIRST", "SECOND", "THIRD");
  assertThat(result.indexOf("FIRST")).isLessThan(result.indexOf("SECOND"));
  assertThat(result.indexOf("SECOND")).isLessThan(result.indexOf("THIRD"));
 }
 @Test void filtersByWorkOrder() throws Exception {
  add(81002L, "IN-SCOPE"); add(81003L, "OUT-OF-SCOPE");
  assertThat(list(81002L)).contains("IN-SCOPE").doesNotContain("OUT-OF-SCOPE");
 }
}
